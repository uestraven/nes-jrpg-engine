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


def signed8(value):
    """A byte as two's complement. player_off_x holds -1..-15 travelling left
    or up, stored as $FF..$F1; adding it as an unsigned byte is wrong by 256,
    which is the defect that put the camera a screen away from the player."""
    return value - 256 if value >= 128 else value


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
    """Every DISPLAYED palette region, against the compiled world.

    M1-B's version of this walked attribute byte indices directly, because the
    viewport was the nametable and the two were the same thing. Under M1-C a
    world tile lands at ring position (W mod 32, R mod 60) across two physical
    nametables, and the camera can be anywhere -- so this walks the DISPLAYED
    metatiles, maps each through the ring to the attribute byte and quadrant
    that actually serves it, and compares.

    Only displayed regions are checked, and that is deliberate rather than
    convenient. The aliased nametable column holds the world column one screen
    to the right, which on a map narrower than the ring is outside the map
    entirely; its field is never shown, because the leftmost 8 pixels of
    background are blanked. Asserting anything about it would be asserting
    something about memory the player cannot see.
    """

    MAP = 4          # the 64x60 streaming fixture, where nothing is clamped

    def setUp(self):
        # A FRESH session per test. setUpClass shared one, so each test began
        # wherever the previous one had left the camera -- and a failure
        # reported "after walking 200 frames" from a position 350 pixels away
        # from where that leg actually started. Shared mutable state between
        # tests is a defect in the tests, not a saving.
        support.require_world_build()
        self.s = support.WorldSession()
        for _ in range(self.MAP):
            self.s.press(BUTTON_A)
        if self.s.u8("demo_map") != self.MAP:
            self.skipTest("could not select the large map")

    def walk(self, button, frames):
        self.s.nes.set_buttons(0, button)
        self.s.nes.run_frames(frames)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(2)

    def check_displayed(self):
        """Compare every displayed metatile's palette. Returns the mismatches.

        SAMPLED, NOT EXHAUSTIVE over pixels: this checks every displayed
        attribute QUADRANT -- all of them, 16 x 15 of them -- by reading the
        attribute byte the ring maps it to. It does not compare rendered
        pixels; the Mesen qualification does that. Addendum item 6 asks for the
        distinction to be explicit, so it is stated here rather than implied.
        """
        s = self.s
        grid, mw, mh = compiled_map_palettes(s, self.MAP)
        # THE COMMITTED CAMERA, not the proposed one. cam_x is what the main
        # thread has just computed for the NEXT frame; cam_shown is what the
        # NMI last gave the PPU, and therefore what the picture on screen
        # actually shows. Using cam_x evaluates a viewport one pixel ahead of
        # the display.
        #
        # This mattered: with cam_x, sampling in the single frame between a
        # camera crossing a tile boundary and the streamer servicing it
        # reported 8 tile columns of corruption at the top of the screen, on
        # both this build and the owner-tested baseline. There was no
        # corruption -- the oracle was looking at a row the display had not
        # reached. See M1C_SEAM_OPTIMIZATION.md §F2.
        cam_x, cam_y = s.u16("cam_shown_x"), s.u16("cam_shown_y")
        bad = []
        # Displayed background starts at x = 8: the leftmost 8 pixels are
        # blanked, so the metatile there is not shown.
        for sy in range(0, 240, 8):
            for sx in range(8, 256, 8):
                wtx = (cam_x + sx) // 8          # world tile
                wty = (cam_y + sy) // 8
                mtx, mty = wtx // 2, wty // 2
                if not (0 <= mtx < mw and 0 <= mty < mh):
                    continue
                vcol, vrow = wtx % 32, wty % 60
                half = 0 if vrow < 30 else 64
                r = vrow if vrow < 30 else vrow - 30
                index = half + (r // 4) * 8 + (vcol // 4)
                shift = (((r % 4) // 2) * 2 + ((vcol % 4) // 2)) * 2
                base = 0x23C0 if vrow < 30 else 0x2BC0
                byte = s.nes.ppu.vram_read(base + (index & 63))
                got = (byte >> shift) & 0x03
                want = grid[(mtx, mty)]
                if got != want:
                    bad.append((sx, sy, wtx, wty, got, want))
        return bad

    def test_every_displayed_palette_region_matches_the_world(self):
        bad = self.check_displayed()
        self.assertEqual(
            bad[:6], [],
            f"{len(bad)} displayed palette regions disagree with the compiled "
            f"map; first few (screen x, screen y, world tile x, world tile y, "
            f"got, want): {bad[:6]}")

    def test_palettes_stay_correct_after_scrolling_in_all_directions(self):
        """The regression that matters: streaming must leave the attribute
        table correct, not merely plausible."""
        for button, frames in ((BUTTON_RIGHT, 200), (BUTTON_DOWN, 200),
                               (BUTTON_LEFT, 120), (BUTTON_UP, 120)):
            self.walk(button, frames)
            bad = self.check_displayed()
            self.assertEqual(
                bad[:4], [],
                f"after walking {frames} frames, {len(bad)} regions wrong: "
                f"{bad[:4]}")

    def test_palettes_stay_correct_across_the_nametable_row_boundary(self):
        """Walking down past world tile row 30 crosses from the first physical
        nametable into the second. The ring mapping is what makes that
        invisible, and this is the test that it is."""
        self.walk(BUTTON_DOWN, 16 * 20)       # ~20 metatiles down
        self.assertGreater(self.s.u16("cam_y"), 240,
                           "this test needs the camera past the boundary")
        bad = self.check_displayed()
        self.assertEqual(bad[:4], [], f"{len(bad)} regions wrong: {bad[:4]}")

    def test_mixed_palette_regions_are_actually_present(self):
        """Guards the three tests above: on uniform terrain they would pass
        while proving nothing. The large map's adversarial block changes
        palette on every metatile in both axes."""
        s = self.s
        grid, mw, mh = compiled_map_palettes(s, self.MAP)
        # the authored adversarial region: columns 38-48, rows 50-55
        seen = {grid[(x, y)] for x in range(38, 49) for y in range(50, 56)}
        self.assertEqual(seen, {0, 1, 2, 3},
                         f"the adversarial block should use all four "
                         f"palettes, found {sorted(seen)}")


class EmulatedWorldSceneLoadCost(unittest.TestCase):
    """The attribute correction moved work from once per 2x2 block to once per
    metatile -- four times as many merges. That is paid in forced blank, so the
    question is whether the window still fits. Measured, not assumed."""

    # One NTSC frame is 29,780.5 CPU cycles. A scene load has always spanned
    # more than one frame of forced blank; the bound here is deliberately loose
    # because the figure that matters is the one the test prints, and a tight
    # bound would turn an unrelated change into a mysterious failure.
    #
    # M1-C RAISED THIS from 8 frames to 40. M1-B's scene load wrote one
    # nametable -- 1,040 bytes; M1-C fills BOTH physical nametables plus the
    # attribute shadow, 2,048 bytes, and performs a map lookup for each of
    # 1,920 tiles. Assignment 007 section 9 permits rendering-disabled bulk
    # initialisation at demonstration map selection, and forbids it only for
    # ordinary scrolling updates -- which never disable rendering.
    #
    # It is a visible black interval when changing map, and it is reported in
    # the owner validation instructions rather than left to be discovered.
    FRAME_CYCLES = 29781
    MAX_FRAMES = 40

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

    def test_the_player_starts_where_the_map_header_says(self):
        """M1-B derived the start from the view origin as `view + (8, 7)`, the
        centre of the fixed viewport. M1-C reads a validated `spawn` from the
        map header instead, because there is no viewport to be the centre of
        and because a derived centre put the player inside a tree on the large
        map.

        This test asserted `view + (8, 7)` until M1-C and kept passing, because
        on the default map the header's spawn happens to be exactly that. It was
        therefore measuring a coincidence rather than the engine -- the same way
        the metasprite position test was. It now reads the header.
        """
        s = self.s
        self.assertEqual(self.pos(),
                         (s.u8("map_init_mt_x"), s.u8("map_init_mt_y")),
                         "the player is not at the spawn the map declares")
        self.assertEqual(s.u8("player_step"), 0, "idle on arrival")
        self.assertEqual(s.u8("player_dir"), 0, "DIR_DOWN")
        self.assertEqual(s.u8("player_off_x"), 0, "on the metatile grid")
        self.assertEqual(s.u8("player_off_y"), 0, "on the metatile grid")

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


class EmulatedCameraTracking(unittest.TestCase):
    """The camera, which replaces M1-B's fixed viewport.

    M1-B confined the player to the viewport and this class asserted that
    confinement. Assignment 007 section 8 removes it from normal exploration,
    so those two expectations are legitimately superseded and are replaced here
    by the behaviour that took their place: the camera follows, and it clamps.
    """

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()
        # The 64x60 streaming map, whose spawn is a path intersection with a
        # clear route in all four directions. The 32x30 overworld was used
        # first and its river blocked the eastward route before the test could
        # reach the old viewport boundary -- correct engine behaviour, wrong
        # fixture for a camera test.
        for _ in range(4):
            self.s.press(BUTTON_A)
        if self.s.u8("demo_map") != 4:
            self.skipTest("could not select the large map")

    def cam(self):
        return self.s.u16("cam_x"), self.s.u16("cam_y")

    def test_the_player_crosses_the_old_viewport_boundary(self):
        """The point of the milestone. The M1-B viewport was 16 metatiles
        wide; the player must walk past column 16 without interruption."""
        start_x = self.s.u8("player_mt_x")
        self.s.nes.set_buttons(0, BUTTON_RIGHT)
        self.s.nes.run_frames(STEP_FRAMES * 14)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES)
        self.assertGreater(self.s.u8("player_mt_x"), 16,
                           "the player did not get past the old viewport edge")
        self.assertGreater(self.s.u16("cam_x"), 0, "the camera followed")

    def test_the_camera_is_stable_when_idle(self):
        self.s.nes.set_buttons(0, BUTTON_RIGHT)
        self.s.nes.run_frames(STEP_FRAMES * 3)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES)
        before = self.cam()
        self.s.nes.run_frames(90)
        self.assertEqual(self.cam(), before,
                         "the camera drifted while the player stood still")

    def test_the_camera_is_stable_when_movement_is_blocked(self):
        """A refused step does not move the player, so it must not move the
        camera either."""
        self.s.nes.set_buttons(0, BUTTON_LEFT)
        self.s.nes.run_frames(STEP_FRAMES * 30)
        before = self.cam()
        blocked_before = self.s.u16("player_blocked")
        self.s.nes.run_frames(STEP_FRAMES * 4)
        self.s.nes.set_buttons(0, 0)
        self.assertGreater(self.s.u16("player_blocked"), blocked_before,
                           "this test needs the player to be blocked")
        self.assertEqual(self.cam(), before,
                         "the camera moved while the player was blocked")

    def test_the_camera_clamps_at_the_map_origin(self):
        self.s.nes.set_buttons(0, BUTTON_LEFT)
        self.s.nes.run_frames(STEP_FRAMES * 30)
        self.s.nes.set_buttons(0, BUTTON_UP)
        self.s.nes.run_frames(STEP_FRAMES * 30)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES)
        self.assertEqual(self.cam(), (0, 0),
                         "the camera should be clamped at the top-left")

    def test_the_camera_clamps_and_never_exceeds_its_limits(self):
        """cam_max is map pixels minus the screen. The camera must never go
        past it in either axis, however long the player walks.

        This checks the INVARIANT rather than that a particular route reaches
        the corner: the large map's river is crossable only at two bridges, so
        a blind 'hold right' legitimately stops short. An earlier version
        asserted arrival and failed on the terrain rather than on the camera.
        """
        mx = self.s.u16("cam_max_x")
        my = self.s.u16("cam_max_y")
        self.assertGreater(mx, 0, "this test needs a map wider than a screen")
        self.assertGreater(my, 0, "and taller than one")
        for button in (BUTTON_RIGHT, BUTTON_DOWN, BUTTON_RIGHT, BUTTON_DOWN):
            self.s.nes.set_buttons(0, button)
            for _ in range(STEP_FRAMES * 30):
                self.s.nes.run_frames(1)
                self.assertLessEqual(self.s.u16("cam_x"), mx,
                                     "cam_x exceeded cam_max_x")
                self.assertLessEqual(self.s.u16("cam_y"), my,
                                     "cam_y exceeded cam_max_y")
            self.s.nes.set_buttons(0, 0)
            self.s.nes.run_frames(2)
        self.assertGreater(self.s.u16("cam_x") + self.s.u16("cam_y"), 400,
                           "the camera should have travelled a long way")

    def test_the_camera_reverses_cleanly(self):
        """No inertia, so a reversal is immediate and symmetric."""
        self.s.nes.set_buttons(0, BUTTON_RIGHT)
        self.s.nes.run_frames(STEP_FRAMES * 4)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES)
        there = self.s.u16("cam_x")
        self.s.nes.set_buttons(0, BUTTON_LEFT)
        self.s.nes.run_frames(STEP_FRAMES * 4)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES)
        back = self.s.u16("cam_x")
        self.assertLess(back, there, "the camera came back")

    def test_a_one_screen_map_does_not_scroll(self):
        """The village is exactly one screen, so cam_max is zero on both axes
        and the camera must never move -- Assignment 007 section 7's
        'maps equal to the visible playfield'."""
        s = support.WorldSession()          # map 0: the 16x15 village
        self.assertEqual(s.u8("demo_map"), 0)
        self.assertEqual(s.u16("cam_max_x"), 0)
        self.assertEqual(s.u16("cam_max_y"), 0)
        for button in (BUTTON_RIGHT, BUTTON_DOWN, BUTTON_LEFT, BUTTON_UP):
            s.nes.set_buttons(0, button)
            s.nes.run_frames(STEP_FRAMES * 10)
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(2)
            self.assertEqual((s.u16("cam_x"), s.u16("cam_y")), (0, 0),
                             "a one-screen map must not scroll")

    def test_the_player_spawns_where_the_map_says(self):
        """M1-B centred the player in the viewport. The spawn is now a
        validated field of the map resource, and the pipeline refuses a map
        whose spawn is not enterable."""
        s = support.WorldSession()
        self.assertEqual((s.u8("player_mt_x"), s.u8("player_mt_y")),
                         (s.u8("map_init_mt_x"), s.u8("map_init_mt_y")))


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
        the compiled tile index must follow.

        Sampled while IDLE after a complete step, so the pose is always
        POSE_STAND and the four frames are 0, 3, 6 and 9 -- tiles 0, 12, 24
        and 36. The earlier version ran a fixed 8 frames and then 6, which was
        half a step at the approved speed, so it sampled mid-stride and the
        pose it caught depended on the walk timer. It reported three distinct
        tiles rather than four for that reason, not because the artwork was
        wrong.
        """
        seen = {}
        for button, expect_dir in ((BUTTON_UP, 1), (BUTTON_LEFT, 2),
                                   (BUTTON_RIGHT, 3), (BUTTON_DOWN, 0)):
            tap_step(self.s, button)
            self.assertEqual(self.s.u8("player_dir"), expect_dir)
            self.assertEqual(self.s.u8("player_step"), 0, "must be idle")
            self.assertEqual(self.s.u8("player_pose"), 0, "POSE_STAND")
            # REAL OAM LAGS RAM BY ONE FRAME, and that is the OAM path working
            # as designed rather than a defect: the main thread composes the
            # shadow during a frame and the NMI uploads it at the START of the
            # next vertical blank. Reading ppu.oam immediately after the step
            # completes therefore sees the frame composed with the last WALK
            # pose, not the standing pose that is already in RAM. One more
            # frame lets the DMA deliver it.
            self.s.nes.run_frames(2)
            seen[expect_dir] = self.s.nes.ppu.oam[1]     # tile of sprite 0
        self.assertEqual(len(set(seen.values())), 4,
                         f"four facings produced {len(set(seen.values()))} "
                         f"distinct tiles: {seen}")
        self.assertEqual([seen[d] for d in (0, 1, 2, 3)], [0, 12, 24, 36],
                         "frame = facing * 3 + pose, four tiles per frame")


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
        for it rather than the test being written around it.

        CAMERA-RELATIVE, not viewport-relative. This test previously subtracted
        M1-B's `view_mt_x`/`view_mt_y`, which M1-C replaced with the camera. It
        kept passing on a one-screen map only because both the viewport origin
        and the camera are zero there -- so it would have gone on passing while
        measuring nothing on every map that scrolls.
        """
        s = self.s
        world_x = s.u8("player_mt_x") * 16 + signed8(s.u8("player_off_x"))
        world_y = s.u8("player_mt_y") * 16 + signed8(s.u8("player_off_y"))
        x = world_x - s.u16("cam_shown_x")
        y = world_y - s.u16("cam_shown_y")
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


# ---------------------------------------------------------------------------
# The re-derived production vertical-blank budget. Assignment 007 section 13.
# ---------------------------------------------------------------------------

VBLANK_CYCLES = 2273            # NTSC, 20 scanlines x 113.667 CPU cycles
INTERRUPT_ENTRY = 13            # 7 for the NMI sequence, up to 6 for the
                                # in-flight instruction to retire: cycles the
                                # measurement below starts too late to see


class EmulatedProductionVblankBudget(unittest.TestCase):
    """The budget is re-derived by measurement, and enforced, not inherited.

    M0's 96-byte figure was derived against a vertical blank with nothing else
    in it. The production ROM runs OAM DMA every frame, which takes 513 of the
    2,273 cycles before the queue is touched, so the figure has to be redone.
    `Q_BUDGET_WORLD` in world.inc carries the derivation; this class is the
    measurement it rests on.

    WHAT INTERVAL IS TIMED, and why it is not the whole NMI. The handler's last
    PPU register write is the second PPUSCROLL store. `input_poll`, `apu_tick`
    and the frame counters run after it and touch no PPU register, so they may
    legitimately continue once rendering has resumed -- they need only finish
    before the next NMI, 29,780 cycles away. Timing the whole handler instead
    overstates the vblank cost by about 610 cycles and makes a comfortable
    budget look like an overrun. That mistake was made once here; these tests
    time entry to the last scroll write, which is the interval that must fit.
    """

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()
        for _ in range(4):
            self.s.press(BUTTON_A)
        if self.s.u8("demo_map") != 4:
            self.skipTest("could not select the large map")

    # ------------------------------------------------------------- measuring
    def sweep(self, frames_per_direction=240):
        """-> {queue_bytes: worst vblank-critical cycles} over all four axes.

        Returns the worst case per queue occupancy rather than an average,
        because a budget is a statement about the worst frame.
        """
        s = self.s
        ram, cpu = s.nes.ram, s.nes.cpu
        nmi = s.addr("nmi_handler")
        poll = s.addr("input_poll")      # the first instruction after the
                                         # last PPU register write
        qlen = s.addr("ppubuf_len") & 0x07FF
        worst = {}
        for button in (BUTTON_RIGHT, BUTTON_DOWN, BUTTON_LEFT, BUTTON_UP):
            s.nes.set_buttons(0, button)
            seen = 0
            while seen < frames_per_direction:
                if cpu.pc == nmi:
                    occupancy = ram[qlen]
                    start, sp = cpu.cycles, cpu.sp
                    critical = None
                    for _ in range(5000):
                        s.nes.step_instruction()
                        if critical is None and cpu.pc == poll:
                            critical = cpu.cycles - start
                        if cpu.sp > sp + 2:     # the handler has unwound
                            break
                    seen += 1
                    if critical is not None:
                        worst[occupancy] = max(worst.get(occupancy, 0),
                                               critical)
                else:
                    s.nes.step_instruction()
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(2)
        return worst

    def test_the_vblank_critical_interval_fits_with_a_documented_margin(self):
        """The acceptance measurement. Section 13 requires the budget be
        enforced with a margin preserved, so a margin that has quietly
        evaporated must fail here rather than be discovered on hardware."""
        worst = self.sweep()
        self.assertTrue(worst, "no streaming frames were observed")
        peak = max(worst.values())
        charged = peak + INTERRUPT_ENTRY
        margin = VBLANK_CYCLES - charged
        self.assertGreater(
            margin, 0,
            f"the vblank-critical NMI interval is {charged} cycles including "
            f"interrupt entry, which overruns the {VBLANK_CYCLES}-cycle "
            f"vertical blank")
        # A margin is only a margin if it is big enough to absorb something.
        # Ten per cent is the figure world.inc's derivation is written against.
        self.assertGreaterEqual(
            margin, VBLANK_CYCLES // 10,
            f"only {margin} cycles of vertical blank remain "
            f"({margin / VBLANK_CYCLES:.1%}); world.inc's derivation claims a "
            f"margin of about 15% and the budget must be reduced if that is no "
            f"longer true")

    def test_the_measured_cost_model_still_predicts_the_budget(self):
        """The derivation in world.inc is arithmetic on two measured numbers --
        a fixed cost and a per-byte cost. If either moves, the budget it
        produced is wrong even though nothing has overrun yet, so the model is
        checked rather than only its conclusion."""
        worst = self.sweep()
        occupancies = sorted(worst)
        self.assertGreaterEqual(len(occupancies), 3,
                                "too few distinct queue occupancies to fit a "
                                "cost model")
        lo, hi = occupancies[0], occupancies[-1]
        per_byte = (worst[hi] - worst[lo]) / (hi - lo)
        fixed = worst[lo] - per_byte * lo

        # Both from the measurement recorded in world.inc. The tolerance is
        # wide enough to survive a different map or route and narrow enough
        # that adding work to the handler fails the test.
        self.assertAlmostEqual(
            fixed, 671, delta=60,
            msg=f"the fixed vblank-critical cost is now {fixed:.0f} cycles, "
                f"not the ~671 world.inc's budget is derived from")
        self.assertAlmostEqual(
            per_byte, 15.88, delta=1.5,
            msg=f"a queue byte now costs {per_byte:.2f} cycles, not the "
                f"~15.88 world.inc's budget is derived from")

        # And the conclusion: the budget must be inside the ceiling the model
        # gives, which is what makes Q_BUDGET_WORLD a derived number rather
        # than a guess.
        ceiling = (VBLANK_CYCLES - INTERRUPT_ENTRY - fixed) / per_byte
        self.assertLessEqual(
            CFG_MOVE["Q_BUDGET_WORLD"], ceiling,
            f"Q_BUDGET_WORLD is {CFG_MOVE['Q_BUDGET_WORLD']} but the measured "
            f"ceiling is {ceiling:.0f} bytes")

    # ------------------------------------------------------------- enforcing
    def test_the_queue_never_exceeds_the_budget_while_exploring(self):
        """str_qpeak is the high-water mark the main thread records before the
        NMI drains the queue. Sampling ppubuf_len from the test instead would
        always read zero, because a frame boundary is exactly where the flush
        has just happened."""
        s = self.s
        for button in (BUTTON_RIGHT, BUTTON_DOWN, BUTTON_LEFT, BUTTON_UP):
            s.hold(button, 300)
            s.release()
        budget = CFG_MOVE["Q_BUDGET_WORLD"]
        self.assertLessEqual(
            s.u8("str_qpeak"), budget,
            f"the queue reached {s.u8('str_qpeak')} bytes against a budget of "
            f"{budget}")
        self.assertEqual(
            s.u16("str_overflow"), 0,
            "a VRAM update was refused during ordinary exploration, so the "
            "budget is too small for the work the streamer is asked to do")

    def call(self, name, limit=2000):
        """Call a routine directly and return the processor status.

        Used to exercise the budget gate at occupancies ordinary gameplay does
        not reach. The WORLD segment is in a fixed bank, so an ordinary jsr
        reaches it with banking in its default state.
        """
        s = self.s
        nes, cpu = s.nes, s.nes.cpu
        sentinel = 0x8000
        sp = cpu.sp
        nes.ram[0x0100 + sp] = ((sentinel - 1) >> 8) & 0xFF
        nes.ram[0x0100 + ((sp - 1) & 0xFF)] = (sentinel - 1) & 0xFF
        cpu.sp = (sp - 2) & 0xFF
        cpu.pc = s.addr(name)
        for _ in range(limit):
            nes.step_instruction()
            if cpu.pc == sentinel:
                return cpu.p
        raise AssertionError(f"{name} did not return within {limit} "
                             f"instructions")

    def attempt(self, occupancy, payload):
        """Offer the gate a `payload`-byte command with the queue already
        `occupancy` bytes deep. -> (refused, resulting ppubuf_len)."""
        s = self.s
        qlen = s.addr("ppubuf_len") & 0x07FF
        s.nes.ram[qlen] = occupancy
        for i, name in enumerate(("tmp0", "tmp1", "tmp2", "tmp3")):
            s.nes.ram[s.addr(name) & 0x07FF] = (0x23, 0xC0, 0, payload)[i]
        # Any readable source will do; the queue copies the payload out.
        s.nes.ram[s.addr("ptr") & 0x07FF] = s.addr("attr_shadow") & 0xFF
        s.nes.ram[(s.addr("ptr") & 0x07FF) + 1] = s.addr("attr_shadow") >> 8
        status = self.call("stream_queue_bytes")
        return bool(status & 0x01), s.nes.ram[qlen]

    def test_the_budget_gate_refuses_rather_than_exceeding_the_budget(self):
        """The enforcement itself. Without this the budget would be a comment.

        Checked either side of the boundary, because a gate that refuses
        everything would pass a one-sided test while silently breaking the
        engine -- and a gate that refuses nothing is what the budget exists to
        prevent.
        """
        budget = CFG_MOVE["Q_BUDGET_WORLD"]
        header = CFG_MOVE["Q_CMD_HEADER"]
        payload = 8

        exact = budget - header - payload       # fills the budget precisely
        refused, length = self.attempt(exact, payload)
        self.assertFalse(refused,
                         f"a command that exactly fills the budget was "
                         f"refused at occupancy {exact}")
        self.assertEqual(length, budget,
                         "the accepted command did not land at the budget")

        refused, length = self.attempt(exact + 1, payload)
        self.assertTrue(refused,
                        f"a command one byte over the budget was ACCEPTED at "
                        f"occupancy {exact + 1}; the budget is not enforced")
        self.assertEqual(
            length, exact + 1,
            "the refused command still modified the queue, so it was "
            "partially applied -- a torn tile run no later crossing repairs")

    def test_a_refused_command_is_counted_not_silently_dropped(self):
        """Section 12 requires queue exhaustion be deterministic AND
        instrumented. A drop that nothing records is indistinguishable from
        correct streaming until the display is wrong.

        HOW THIS TEST CHANGED, and why. It used to force a full queue and then
        walk, expecting the streamer to append and be refused. That stopped
        working -- correctly -- once `stream_update` learned to DEFER when the
        queue is occupied, because deferring is what stops a one-frame timing
        hiccup becoming permanent corruption. The test was asserting the
        behaviour the fix removed, and it failed, which is what a good test
        does when the thing it describes changes.

        The claim still needs proving, so it is now proved against the counting
        path itself: `attr_queue_byte` is called directly with no room left,
        which is the one place a refusal can still originate.
        """
        s = self.s
        ram = s.nes.ram
        qlen = s.addr("ppubuf_len") & 0x07FF
        before = s.u16("str_overflow")

        # A shadow byte that differs from the mirror, so the write is not
        # skipped as redundant before the budget is ever consulted.
        idx = 3
        ram[(s.addr("attr_shadow") & 0x07FF) + idx] = 0x55
        ram[(s.addr("attr_mirror") & 0x07FF) + idx] = 0xAA
        ram[s.addr("tmp5") & 0x07FF] = idx
        ram[qlen] = CFG_MOVE["Q_BUDGET_WORLD"]      # no room for anything

        self.call("attr_queue_byte")

        self.assertEqual(
            s.u16("str_overflow"), before + 1,
            "a refused attribute write was not counted, so a dropped update "
            "would be invisible")
        self.assertEqual(
            ram[qlen], CFG_MOVE["Q_BUDGET_WORLD"],
            "the refused command still modified the queue")


class EmulatedStreamingScheduler(unittest.TestCase):
    """One line per FRAME, and never on top of an unflushed queue.

    Both of these were defects the stability run found, and both are the kind
    that appear a couple of times in a thousand frames -- so each has a test
    that reproduces the condition deliberately rather than waiting for it.
    """

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()
        for _ in range(4):
            self.s.press(BUTTON_A)
        if self.s.u8("demo_map") != 4:
            self.skipTest("could not select the large map")

    def test_no_frame_ever_streams_both_a_column_and_a_row(self):
        """84 + 48 = 132 queue bytes against a budget of 84, and about 30,000
        cycles against the 29,780 a frame has. A direction change can make both
        axes due in the same frame even without diagonal movement."""
        s = self.s
        legs = ((BUTTON_RIGHT, 150), (BUTTON_DOWN, 150),
                (BUTTON_LEFT, 90), (BUTTON_UP, 90),
                (BUTTON_DOWN, 40), (BUTTON_RIGHT, 40),
                (BUTTON_UP, 40), (BUTTON_LEFT, 40))
        prev = (s.u16("str_cols"), s.u16("str_rows"))
        both = []
        flown = 0
        while flown < 3000:
            for button, length in legs:
                s.nes.set_buttons(0, button)
                for _ in range(length):
                    s.nes.run_frames(1)
                    flown += 1
                    now = (s.u16("str_cols"), s.u16("str_rows"))
                    if now[0] > prev[0] and now[1] > prev[1]:
                        both.append((flown, s.u16("cam_x"), s.u16("cam_y")))
                    prev = now
                s.nes.set_buttons(0, 0)
                if flown >= 3000:
                    break
        self.assertEqual(
            both[:4], [],
            f"{len(both)} frames streamed a column AND a row; the first few "
            f"(frame, cam x, cam y): {both[:4]}")

    def test_streaming_defers_rather_than_appending_to_a_full_queue(self):
        """The NMI gates queue_flush on nmi_ready, so a missed frame leaves a
        line in the queue. Appending on top of it is what turned a one-frame
        hiccup into permanent palette corruption."""
        s = self.s
        ram, cpu = s.nes.ram, s.nes.cpu
        nmi = s.addr("nmi_handler")
        qlen = s.addr("ppubuf_len") & 0x07FF

        before = (s.u16("str_cols"), s.u16("str_rows"), s.u16("str_overflow"))
        s.nes.set_buttons(0, BUTTON_RIGHT)
        # Put a plausible stale line in the queue where the streamer will see
        # it -- after the handler unwinds, before the main thread runs.
        for _ in range(40):
            while cpu.pc != nmi:
                s.nes.step_instruction()
            sp = cpu.sp
            while cpu.sp <= sp + 2:
                s.nes.step_instruction()
            ram[qlen] = 75
            while cpu.pc != nmi:
                s.nes.step_instruction()
        s.nes.set_buttons(0, 0)
        after = (s.u16("str_cols"), s.u16("str_rows"), s.u16("str_overflow"))

        self.assertEqual(
            after[2], before[2],
            "an update was refused while the queue was occupied, so the "
            "streamer appended instead of deferring")
        self.assertEqual(
            (after[0], after[1]), (before[0], before[1]),
            "a line was streamed into an occupied queue")

    def test_a_deferred_line_is_streamed_on_a_later_frame(self):
        """Deferring must not lose the line. The cursors are compared, not
        counted, and this is the test that they are -- without it the two
        deferrals above would be indistinguishable from dropping the work."""
        s = self.s
        before = s.u16("str_cols") + s.u16("str_rows")
        s.hold(BUTTON_RIGHT, 200)
        s.release()
        s.hold(BUTTON_DOWN, 200)
        s.release()
        after = s.u16("str_cols") + s.u16("str_rows")
        # 400 px of travel at 8 px per tile line is ~50 lines, in two axes.
        self.assertGreaterEqual(
            after - before, 40,
            f"only {after - before} lines streamed over 400 pixels of travel; "
            f"deferral is dropping work rather than postponing it")
        self.assertEqual(s.u16("str_overflow"), 0)
        self.assertEqual(s.u16("missed_count"), 0)


def compiled_map_tiles(session, map_id):
    """(col,row) -> (tl, tr, bl, br) native tile indices for every metatile.

    The palette counterpart of this already existed; the TILE counterpart did
    not, and its absence is why a scene-preparation defect reached the Mesen
    qualification before any Python test saw it.
    """
    table = session.addr("world_map_table") + map_id * 2
    header = session.prg(table) | (session.prg(table + 1) << 8)
    width = session.prg(header + 4)
    height = session.prg(header + 5)
    rows_ptr = session.prg(header + 12) | (session.prg(header + 13) << 8)
    quads = [session.addr(n) for n in
             ("mt_tile_tl", "mt_tile_tr", "mt_tile_bl", "mt_tile_br")]
    grid = {}
    for row in range(height):
        entry = rows_ptr + row * 2
        row_addr = session.prg(entry) | (session.prg(entry + 1) << 8)
        for col in range(width):
            index = session.prg(row_addr + col)
            grid[(col, row)] = tuple(session.prg(q + index) for q in quads)
    return grid, width, height


def ring_tile_address(world_tile_x, world_tile_y):
    """The physical VRAM address serving a world TILE, under the M1-C ring.

    Columns ring modulo 32 and stay in the same physical nametable, because
    horizontal mirroring ignores the bit coarse-X wrap toggles. Rows ring
    modulo 60 and DO cross, because coarse Y wraps at 29 and toggles the
    nametable select. NAMETABLE_MANAGEMENT.md section 2.
    """
    vcol = world_tile_x % 32
    vrow = world_tile_y % 60
    base = 0x2000 if vrow < 30 else 0x2800
    return base + (vrow % 30) * 32 + vcol


class EmulatedWorldNametableTiles(unittest.TestCase):
    """Every displayed TILE, against the compiled map, through the ring.

    The attribute oracle has a counterpart class; this is the tile one, and it
    was added after `qualify_world.lua` found a scene-preparation defect that
    no Python test could see. The lesson is recorded rather than just fixed:
    there were two oracles' worth of surface and only one oracle.
    """

    def check(self, session, map_id, skip_masked=True):
        """Every displayed tile against the compiled map, through the ring.

        THE EXEMPTION IS ONE COLUMN'S *MASKED PIXELS*, NOT ONE COLUMN.
        Physical column tx0 appears TWICE on screen: at x 0..7-s, which the
        PPUMASK strip hides, and again at x 256-s..255, which is fully visible.
        Both occurrences read the same memory, so that memory must match the
        world column the RIGHT-EDGE occurrence needs -- world column tx0 + 32.

        This method used to `continue` on tx == tx0 and so excused both
        occurrences. A wrong tile in the visible right-edge sliver could not be
        detected by the oracle that runs 36,230 times in the stability run.
        Assignment 007-E section 7 required that closed.

        So tx0 is still checked, but against tx0 + 32 -- the column whose
        sliver is visible -- and only when the sliver exists (s > 0). At s = 0
        the column is entirely inside the mask and genuinely exempt.
        """
        grid, mw, mh = compiled_map_tiles(session, map_id)
        # The COMMITTED camera -- see the note in
        # EmulatedWorldAttributePalettes.check_displayed. cam_shown is what the
        # NMI gave the PPU and so what is on screen; cam_x is one frame ahead.
        cam_x = session.u16("cam_shown_x")
        cam_y = session.u16("cam_shown_y")
        tx0, ty0 = cam_x // 8, cam_y // 8
        fine = cam_x & 7
        bad = []
        for ty in range(ty0, ty0 + 30):
            for tx in range(tx0, tx0 + 32):
                if tx == tx0:
                    if not skip_masked:
                        pass
                    elif fine == 0:
                        # Entirely behind the mask this frame: genuinely exempt.
                        continue
                    else:
                        # The sliver at x 256-s..255 is visible, and it shows
                        # world column tx0 + 32.
                        mtx, mty = (tx + 32) // 2, ty // 2
                        if not (0 <= mtx < mw and 0 <= mty < mh):
                            continue
                        want = grid[(mtx, mty)][(ty % 2) * 2 + ((tx + 32) % 2)]
                        got = session.nes.ppu.vram_read(
                            ring_tile_address(tx, ty))
                        if got != want:
                            bad.append((tx, ty, got, want))
                        continue
                mtx, mty = tx // 2, ty // 2
                if not (0 <= mtx < mw and 0 <= mty < mh):
                    continue
                want = grid[(mtx, mty)][(ty % 2) * 2 + (tx % 2)]
                got = session.nes.ppu.vram_read(ring_tile_address(tx, ty))
                if got != want:
                    bad.append((tx, ty, got, want))
        return bad

    def test_every_displayed_tile_matches_the_map_on_every_map(self):
        """Including the maps whose camera cannot move. A one-screen map is
        where the scene-preparation defect lived, because the camera sits at
        x = 0 and the leftmost metatile's visible half is on screen."""
        s = support.WorldSession()
        for map_id in range(4):
            limit = 8
            while s.u8("demo_map") != map_id and limit:
                s.press(BUTTON_A)
                limit -= 1
            if s.u8("demo_map") != map_id:
                self.skipTest(f"could not select map {map_id}")
            bad = self.check(s, map_id)
            self.assertEqual(
                bad[:4], [],
                f"map {map_id}: {len(bad)} displayed tiles disagree with the "
                f"compiled map; (world tile x, y, got, want): {bad[:4]}")

    def test_tiles_stay_correct_while_scrolling_in_all_directions(self):
        s = support.WorldSession()
        for _ in range(4):
            s.press(BUTTON_A)
        if s.u8("demo_map") != 4:
            self.skipTest("could not select the large map")
        for button, frames in ((BUTTON_RIGHT, 200), (BUTTON_DOWN, 200),
                               (BUTTON_LEFT, 120), (BUTTON_UP, 120)):
            s.hold(button, frames)
            s.release()
            bad = self.check(s, 4)
            self.assertEqual(
                bad[:4], [],
                f"after {frames} frames, {len(bad)} tiles wrong: {bad[:4]}")

    def test_the_leftmost_visible_metatile_has_the_right_palette(self):
        """The regression test for the scene-preparation defect, stated as the
        thing a player would have seen: with the camera stationary at the
        origin, an 8-pixel column at screen x 8-15 rendered in the wrong
        palette, full height, on every map smaller than the scroll range."""
        s = support.WorldSession()
        for map_id in range(4):
            limit = 8
            while s.u8("demo_map") != map_id and limit:
                s.press(BUTTON_A)
                limit -= 1
            if s.u8("demo_map") != map_id or s.u16("cam_x") != 0:
                continue                    # only meaningful at cam_x = 0
            grid, mw, mh = compiled_map_palettes(s, map_id)
            byte = s.nes.ppu.vram_read(0x23C0)
            for field, (mtx, mty) in enumerate(
                    ((0, 0), (1, 0), (0, 1), (1, 1))):
                if mtx >= mw or mty >= mh:
                    continue
                got = (byte >> (field * 2)) & 0x03
                self.assertEqual(
                    got, grid[(mtx, mty)],
                    f"map {map_id}: attribute $23C0 field {field} serves "
                    f"metatile ({mtx},{mty}); PPU has palette {got}, the map "
                    f"says {grid[(mtx, mty)]}. The aliased column must not "
                    f"win this quadrant -- the visible partner must")


class EmulatedWorldStability(unittest.TestCase):
    """Assignment 007 §17. Ten emulated minutes of streaming, with every
    invariant assigned a MONITORING CLASS.

    007-C §6 asked for that distinction, and it was missing: the first version
    walked for 36,230 frames and then checked a handful of things at the end,
    which proves only that the final frame was healthy. A fault that appeared
    at frame 9,000 and repaired itself by frame 36,000 would have passed.

    The three classes, used verbatim in the report this prints:

      EXHAUSTIVE   evaluated on EVERY frame of the run. Reserved for checks
                   cheap enough to afford 36,230 times: saturating counters
                   and a handful of byte comparisons.
      SAMPLED      evaluated every SAMPLE_EVERY frames. The displayed-region
                   oracles cost thousands of VRAM reads each, so running them
                   every frame would make the test hours long. Sampling is
                   stated, never implied.
      END-OF-RUN   evaluated once, at the end. Only for properties that are
                   meaningless mid-run -- "the player came to rest on the
                   grid" cannot be asserted while it is walking.

    Coverage that already exists elsewhere is REFERENCED, not duplicated:

      mapper/bank state, invalid PPU accesses during active rendering and on
      the pre-render line, repeated map selection, forced-blank scene loads
          -> qualify_world_stress.lua (authentic Mesen, 110 s, 22 checks)
      per-frame VRAM traffic and OAM DMA accounting
          -> qualify_world_timing.lua (authentic Mesen, 13 checks)
      pixel-level palette correctness of the seam
          -> qualify_seam_pixels.lua (authentic Mesen, 9 checks)

    SLOW BY DESIGN -- about ten minutes. One test, because the point is the
    single uninterrupted run.
    """

    FRAMES = 36200          # 007 §17's floor; ~10:02 at 60.1 fps
    SAMPLE_EVERY = 1200     # the oracles, ~30 times across the run

    def test_ten_minutes_of_streaming_leaves_every_invariant_intact(self):
        s = support.WorldSession()
        for _ in range(4):
            s.press(BUTTON_A)
        if s.u8("demo_map") != 4:
            self.skipTest("could not select the large map")

        palettes = EmulatedWorldAttributePalettes(
            "test_every_displayed_palette_region_matches_the_world")
        palettes.s = s
        tiles = EmulatedWorldNametableTiles(
            "test_every_displayed_tile_matches_the_map_on_every_map")

        legs = ((BUTTON_RIGHT, 150), (BUTTON_DOWN, 150),
                (BUTTON_LEFT, 90), (BUTTON_UP, 90),
                (BUTTON_DOWN, 40), (BUTTON_RIGHT, 40),
                (BUTTON_UP, 40), (BUTTON_LEFT, 40))

        # ---- violations, collected rather than raised, so the run completes
        # and the report describes the whole ten minutes rather than the first
        # bad frame.
        v = {k: [] for k in ("missed", "overflow", "qpeak", "off_map",
                             "inside_terrain", "cursor_runaway",
                             "camera_escaped", "palette", "tile")}
        exhaustive_frames = 0
        sampled_frames = 0
        peak_cam = (0, 0)
        reversals = 0
        budget = CFG_MOVE["Q_BUDGET_WORLD"]
        mw, mh = s.u8("map_width"), s.u8("map_height")

        def collision_at(mtx, mty):
            table = s.addr("world_map_table") + 4 * 2
            header = s.prg(table) | (s.prg(table + 1) << 8)
            rows = s.prg(header + 12) | (s.prg(header + 13) << 8)
            entry = rows + mty * 2
            row_addr = s.prg(entry) | (s.prg(entry + 1) << 8)
            index = s.prg(row_addr + mtx)
            # Collision class is bits 5-6 of mt_flags (0 open, 1 solid,
            # 2 water) -- METATILE_FORMAT.md. Bits 2-4 are the TERRAIN class,
            # which is non-zero for most metatiles and which the engine
            # deliberately does NOT consult for collision. Reading those by
            # mistake reported the player as standing in blocking terrain on
            # every single sample.
            return (s.prg(s.addr("mt_flags") + index) >> 5) & 0x03

        flown = 0
        while flown < self.FRAMES:
            for button, length in legs:
                if flown >= self.FRAMES:
                    break
                s.nes.set_buttons(0, button)
                for _ in range(length):
                    s.nes.run_frames(1)
                    flown += 1
                    exhaustive_frames += 1

                    # ---------------- EXHAUSTIVE, every frame ----------------
                    if s.u16("missed_count"):
                        v["missed"].append(flown)
                    if s.u16("str_overflow"):
                        v["overflow"].append(flown)
                    if s.u8("str_qpeak") > budget:
                        v["qpeak"].append((flown, s.u8("str_qpeak")))
                    px, py = s.u8("player_mt_x"), s.u8("player_mt_y")
                    if px >= mw or py >= mh:
                        v["off_map"].append((flown, px, py))
                    cx, cy = s.u16("cam_x"), s.u16("cam_y")
                    if cx > s.u16("cam_max_x") or cy > s.u16("cam_max_y"):
                        v["camera_escaped"].append((flown, cx, cy))
                    # The cursor must stay within one tile of the camera, or
                    # streaming has fallen behind in a way the deferrals are
                    # supposed to make impossible.
                    if abs(s.u16("str_col") - cx // 8) > 2:
                        v["cursor_runaway"].append((flown, s.u16("str_col")))
                    peak_cam = (max(peak_cam[0], cx), max(peak_cam[1], cy))

                    # ---------------- SAMPLED, every SAMPLE_EVERY ------------
                    if flown % self.SAMPLE_EVERY == 0:
                        sampled_frames += 1
                        if collision_at(px, py) != 0:
                            v["inside_terrain"].append((flown, px, py))
                        bad = [b for b in palettes.check_displayed()
                               if b[0] > 15]
                        if bad:
                            v["palette"].append((flown, len(bad), bad[0]))
                        bad_t = tiles.check(s, 4)
                        if bad_t:
                            v["tile"].append((flown, len(bad_t), bad_t[0]))
                s.nes.set_buttons(0, 0)
                reversals += 1

        # ------------------------- END-OF-RUN -------------------------------
        for _ in range(MT_PIXELS * 2):
            if s.u8("player_step") == 0:
                break
            s.frames(1)

        metrics = {
            "frames run": flown,
            "frame_count (ROM's own)": s.u16("frame_count"),
            "direction changes": reversals,
            "frames monitored EXHAUSTIVELY": exhaustive_frames,
            "frames monitored SAMPLED": sampled_frames,
            "missed frame deadlines": s.u16("missed_count"),
            "VRAM updates refused": s.u16("str_overflow"),
            "tile columns streamed": s.u16("str_cols"),
            "tile rows streamed": s.u16("str_rows"),
            "attribute bytes queued": s.u16("str_attrs"),
            "attribute writes skipped": s.u16("str_skipped"),
            "queue high-water mark": s.u8("str_qpeak"),
            "steps refused by terrain": s.u16("player_blocked"),
            "peak camera": peak_cam,
            "final camera": (s.u16("cam_x"), s.u16("cam_y")),
            "camera limits": (s.u16("cam_max_x"), s.u16("cam_max_y")),
        }
        report = "\n".join(f"      {k:32s} {val}"
                            for k, val in metrics.items())

        def fail_if(key, label):
            hits = v[key]
            self.assertEqual(
                hits[:3], [],
                f"{label}: {len(hits)} occurrence(s), first few {hits[:3]}"
                f"\n{report}")

        # EXHAUSTIVE
        fail_if("missed", "a frame deadline was missed")
        fail_if("overflow", "a VRAM update was refused")
        fail_if("qpeak", "the queue exceeded its budget")
        fail_if("off_map", "the player left the map")
        fail_if("camera_escaped", "the camera escaped its clamp limits")
        fail_if("cursor_runaway", "a streaming cursor fell behind the camera")
        # SAMPLED
        fail_if("inside_terrain", "the player was inside blocking terrain")
        fail_if("palette", "a displayed palette region disagreed with the map")
        fail_if("tile", "a displayed tile disagreed with the map")
        # END-OF-RUN
        self.assertEqual(s.u8("player_step"), 0,
                         f"a step never completed\n{report}")
        self.assertEqual(s.u8("player_off_x"), 0, "came to rest off-grid")
        self.assertEqual(s.u8("player_off_y"), 0, "came to rest off-grid")
        self.assertGreater(metrics["tile columns streamed"], 100,
                           f"too little streaming for a stability run\n{report}")
        self.assertGreater(metrics["tile rows streamed"], 100,
                           f"vertical streaming barely ran\n{report}")

        print(f"\n    stability, {flown} frames "
              f"({exhaustive_frames} exhaustive, {sampled_frames} sampled):"
              f"\n{report}")


class EmulatedQueueRefusalIntegrity(unittest.TestCase):
    """A refused update must stay owed. Assignment 007-C §5.

    THE DEFECT THIS CLASS EXISTS FOR. `attr_queue_byte` used to copy the
    shadow byte into `attr_mirror` -- the record of what VRAM is believed to
    hold -- and only then offer it to the queue. If the queue refused it, the
    mirror claimed VRAM held a value it had never been given, and
    skip-if-unchanged declined to retry it for the rest of the session. The
    byte was counted in `str_overflow` and never written.

    Counting a refusal is not handling it. The contract is now:

      * `attr_mirror` is written only after the queue ACCEPTS the byte;
      * the streaming cursor advances only if the whole line was accepted, so a
        refused line is re-streamed rather than skipped;
      * re-streaming is idempotent, and `attr_mirror` makes the already-accepted
        bytes skip themselves, so a retry costs only what was missed;
      * it is bounded: `stream_update` will not run at all while the queue is
        occupied, so at most one line per axis is ever outstanding.
    """

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()
        for _ in range(4):
            self.s.press(BUTTON_A)
        if self.s.u8("demo_map") != 4:
            self.skipTest("could not select the large map")

    def call(self, name, limit=4000):
        s = self.s
        nes, cpu = s.nes, s.nes.cpu
        sentinel = 0x8000
        sp = cpu.sp
        nes.ram[0x0100 + sp] = ((sentinel - 1) >> 8) & 0xFF
        nes.ram[0x0100 + ((sp - 1) & 0xFF)] = (sentinel - 1) & 0xFF
        cpu.sp = (sp - 2) & 0xFF
        cpu.pc = s.addr(name)
        for _ in range(limit):
            nes.step_instruction()
            if cpu.pc == sentinel:
                return
        raise AssertionError(f"{name} did not return")

    def test_a_refused_attribute_byte_is_not_recorded_as_submitted(self):
        """The negative control §5 asks for. Without it the integrity fix is
        unobservable: both the broken and the fixed version count the refusal
        identically, and only the mirror tells them apart."""
        s = self.s
        ram = s.nes.ram
        idx = 7
        shadow = s.addr("attr_shadow") & 0x07FF
        mirror = s.addr("attr_mirror") & 0x07FF
        qlen = s.addr("ppubuf_len") & 0x07FF

        ram[shadow + idx] = 0x55
        ram[mirror + idx] = 0xAA            # VRAM really holds $AA
        ram[s.addr("tmp5") & 0x07FF] = idx
        ram[qlen] = CFG_MOVE["Q_BUDGET_WORLD"]      # no room at all
        before = s.u16("str_overflow")

        self.call("attr_queue_byte")

        self.assertEqual(
            s.u16("str_overflow"), before + 1,
            "the refusal was not counted")
        self.assertEqual(
            ram[mirror + idx], 0xAA,
            "attr_mirror was updated for a byte the queue REFUSED, so the "
            "engine now believes VRAM holds a value it was never sent and "
            "skip-if-unchanged will never retry it")

    def test_an_accepted_attribute_byte_is_recorded_as_submitted(self):
        """The other half: if acceptance did not record the byte, every write
        would be re-sent forever and the 'skipped' saving would vanish. A
        one-sided test would pass against a mirror that is never written."""
        s = self.s
        ram = s.nes.ram
        idx = 9
        shadow = s.addr("attr_shadow") & 0x07FF
        mirror = s.addr("attr_mirror") & 0x07FF
        ram[shadow + idx] = 0x1B
        ram[mirror + idx] = 0xE4
        ram[s.addr("tmp5") & 0x07FF] = idx
        ram[s.addr("ppubuf_len") & 0x07FF] = 0      # plenty of room

        self.call("attr_queue_byte")

        self.assertEqual(
            ram[mirror + idx], 0x1B,
            "an accepted byte was not recorded as sent, so it would be "
            "re-queued every crossing for ever")

    def test_a_starved_queue_makes_the_streamer_defer_rather_than_be_refused(self):
        """The designed behaviour, and the reason a refusal is now unreachable
        from the streamer.

        `stream_update` returns immediately when `ppubuf_len` is non-zero, so
        it never offers a line into a partly full queue; and the budget admits
        the worst line (84 bytes) when the queue is empty. Between them,
        `str_overflow` cannot rise during ordinary operation -- the budget gate
        is a backstop, not a working mechanism.

        This test was first written to starve the queue and expect a refusal.
        It got none, which was the correct answer to the wrong question.
        """
        s = self.s
        ram, cpu = s.nes.ram, s.nes.cpu
        nmi = s.addr("nmi_handler")
        qlen = s.addr("ppubuf_len") & 0x07FF

        s.nes.set_buttons(0, BUTTON_RIGHT)
        before = (s.u16("str_cols"), s.u16("str_overflow"))
        cursor = None
        for _ in range(40):
            while cpu.pc != nmi:
                s.nes.step_instruction()
            sp = cpu.sp
            while cpu.sp <= sp + 2:
                s.nes.step_instruction()
            cursor = s.u16("str_col")
            ram[qlen] = CFG_MOVE["Q_BUDGET_WORLD"] - 1   # room for nothing
            while cpu.pc != nmi:
                s.nes.step_instruction()
            self.assertEqual(
                s.u16("str_col"), cursor,
                "the cursor moved while the queue was occupied, so the "
                "streamer ran when it should have deferred")
        s.nes.set_buttons(0, 0)

        self.assertEqual(
            s.u16("str_overflow"), before[1],
            "a refusal was recorded; the streamer offered work into an "
            "occupied queue instead of deferring")
        self.assertEqual(
            s.u16("str_cols"), before[0],
            "a column was streamed into an occupied queue")

    def test_a_line_refused_part_way_leaves_the_cursor_and_the_mirror(self):
        """The cursor backstop, exercised by refusing a line MID-WAY.

        The tile run is queued first and the attribute bytes after it, so
        taking the remaining room away once the tiles are in produces exactly
        the state the contract is about: partially accepted, then refused.

        TWO THINGS HAVE TO BE INJECTED, and the first attempt injected only
        one. Taking the queue away is not enough, because on most crossings
        every attribute byte is already correct and `attr_queue_byte` returns
        at its skip-if-unchanged check before the queue is ever consulted --
        the observed peak occupancy was 39 bytes, all of it tiles. The mirror
        must also be made to disagree with the shadow, so the bytes are
        genuinely offered and genuinely refused.

        This state cannot arise in ordinary operation -- see the test above --
        which is why it has to be injected to be tested at all.
        """
        s = self.s
        ram, cpu = s.nes.ram, s.nes.cpu
        nmi = s.addr("nmi_handler")
        update = s.addr("stream_update")
        qlen = s.addr("ppubuf_len") & 0x07FF
        mirror = s.addr("attr_mirror") & 0x07FF
        shadow = s.addr("attr_shadow") & 0x07FF

        # WHICH FRAME to inject into is not knowable in advance: a crossing at
        # even coarse X queues only tiles, because the attribute write is
        # deferred to phase 1 by the approved schedule, so there is nothing
        # left to refuse after the tiles are in. Rather than predict the
        # parity, inject on every frame that queues anything and stop once a
        # refusal has actually been produced.
        s.nes.set_buttons(0, BUTTON_RIGHT)
        cursor = None
        mirror_after_injection = None
        for _ in range(400):
            while cpu.pc not in (nmi, update):
                s.nes.step_instruction()
            if cpu.pc == nmi:
                sp = cpu.sp
                while cpu.sp <= sp + 2:
                    s.nes.step_instruction()
                continue
            cursor_this = s.u16("str_col")
            injected_here = False
            sp = cpu.sp
            while cpu.sp <= sp:
                s.nes.step_instruction()
                if not injected_here and ram[qlen] > 0:
                    # Take away every remaining byte of room...
                    ram[qlen] = CFG_MOVE["Q_BUDGET_WORLD"]
                    # ...and make every attribute byte look like it still
                    # needs sending, so each is offered and each is refused.
                    for i in range(128):
                        ram[mirror + i] = ram[shadow + i] ^ 0xFF
                    mirror_after_injection = bytes(ram[mirror:mirror + 128])
                    injected_here = True
            if injected_here and s.u16("str_overflow") > 0:
                cursor = cursor_this
                break
        s.nes.set_buttons(0, 0)

        if cursor is None:
            self.skipTest("no partially-accepted line could be produced")

        self.assertGreater(
            s.u16("str_overflow"), 0,
            "the injection produced no refusal, so this test proved nothing")
        self.assertEqual(
            s.u16("str_col"), cursor,
            "the cursor advanced past a line that was refused part way "
            "through, so the remainder of that line is lost and no later "
            "crossing repairs it")

        changed = [i for i in range(128)
                   if ram[mirror + i] != mirror_after_injection[i]]
        self.assertEqual(
            changed, [],
            f"{len(changed)} mirror bytes were recorded as sent while the "
            f"queue was refusing everything (indices {changed[:8]}); a "
            f"refused byte recorded as sent is never retried")


class EmulatedOracleNegativeControls(unittest.TestCase):
    """The oracles must FAIL when the thing they check is broken.

    Assignment 007 §16 asks for negative controls, and `CLAUDE.md` §5 puts it
    bluntly: a bank test that cannot fail is not a bank test. The same applies
    to the M1-C oracles, each of which reports "0 mismatches" on a correct ROM
    -- a number indistinguishable from the one a blind oracle reports.

    These deliberately corrupt VRAM, not the engine. The engine is left alone
    and the comparison is what is under test, so a failure here means the
    oracle is blind rather than that the ROM is wrong. That is the opposite of
    every other test in this file and the reason it is its own class.

    (Re-added after a span-based edit deleted it for the second time. The
    tripwire in `HostDocumentedTestsExist` is what caught it, both times.)
    """

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()
        for _ in range(4):
            self.s.press(BUTTON_A)
        if self.s.u8("demo_map") != 4:
            self.skipTest("could not select the large map")

    def displayed_attr_address(self):
        """An attribute byte that definitely serves displayed metatiles."""
        cam_x = self.s.u16("cam_shown_x")
        cam_y = self.s.u16("cam_shown_y")
        wtx, wty = cam_x // 8 + 10, cam_y // 8 + 10
        vcol, vrow = wtx % 32, wty % 60
        base = 0x23C0 if vrow < 30 else 0x2BC0
        r = vrow % 30
        return base + (r // 4) * 8 + (vcol // 4)

    def test_the_palette_oracle_notices_a_corrupted_attribute_byte(self):
        oracle = EmulatedWorldAttributePalettes(
            "test_every_displayed_palette_region_matches_the_world")
        oracle.s = self.s
        self.assertEqual(
            [b for b in oracle.check_displayed() if b[0] > 15][:2], [],
            "the ROM must be clean before the control is injected")

        addr = self.displayed_attr_address()
        original = self.s.nes.ppu.vram_read(addr)
        # Flip every field to a different palette: a SYSTEMATIC error, which is
        # the class a learned colour comparison could absorb.
        self.s.nes.ppu.vram_write(addr, (~original) & 0xFF)

        self.assertNotEqual(
            oracle.check_displayed(), [],
            f"attribute byte ${addr:04X} was corrupted from ${original:02X} "
            f"to ${(~original) & 0xFF:02X} and the palette oracle reported no "
            f"mismatch, so its zeroes mean nothing")

    def test_the_tile_oracle_notices_a_corrupted_nametable_byte(self):
        oracle = EmulatedWorldNametableTiles(
            "test_every_displayed_tile_matches_the_map_on_every_map")
        self.assertEqual(oracle.check(self.s, 4)[:2], [],
                         "the ROM must be clean before the control is injected")

        cam_x = self.s.u16("cam_shown_x")
        cam_y = self.s.u16("cam_shown_y")
        addr = ring_tile_address(cam_x // 8 + 10, cam_y // 8 + 10)
        original = self.s.nes.ppu.vram_read(addr)
        self.s.nes.ppu.vram_write(addr, (original + 1) & 0xFF)

        self.assertNotEqual(
            oracle.check(self.s, 4), [],
            f"nametable byte ${addr:04X} was changed from {original} to "
            f"{(original + 1) & 0xFF} and the tile oracle reported no "
            f"mismatch")

    def test_the_tile_oracle_does_not_excuse_an_error_as_the_left_seam(self):
        """The oracles skip the masked column by design. That exemption must be
        exactly one column wide, or it becomes a place for real errors to hide
        -- and the scene-preparation defect lived at screen x 8-15, immediately
        beside it."""
        oracle = EmulatedWorldNametableTiles(
            "test_every_displayed_tile_matches_the_map_on_every_map")
        tx0 = self.s.u16("cam_shown_x") // 8
        wty = self.s.u16("cam_shown_y") // 8 + 10

        masked = ring_tile_address(tx0, wty)
        keep = self.s.nes.ppu.vram_read(masked)
        self.s.nes.ppu.vram_write(masked, (keep + 1) & 0xFF)
        self.assertEqual(
            oracle.check(self.s, 4)[:2], [],
            "the masked column is not displayed, so a change there is not a "
            "mismatch -- that is the mechanism scrolling depends on")
        self.s.nes.ppu.vram_write(masked, keep)

        shown = ring_tile_address(tx0 + 1, wty)
        keep = self.s.nes.ppu.vram_read(shown)
        self.s.nes.ppu.vram_write(shown, (keep + 1) & 0xFF)
        self.assertNotEqual(
            oracle.check(self.s, 4), [],
            "the column at screen x 8-15 IS displayed; if the oracle excuses "
            "it too, the exemption is two columns wide and the scene-prep "
            "defect that lived exactly there would be invisible again")

    def test_the_masked_column_exemption_is_only_the_masked_pixels(self):
        """007-E section 7. The aliased column appears TWICE -- hidden at
        x 0..7-s and VISIBLE at x 256-s..255 -- and both read the same memory.
        The exemption must cover the hidden occurrence only.

        Before this, `check` skipped the column outright, so a wrong tile in
        the visible right-edge sliver could not be detected by the oracle that
        runs 36,230 times in the stability run.
        """
        s = self.s
        oracle = EmulatedWorldNametableTiles(
            "test_every_displayed_tile_matches_the_map_on_every_map")

        # Get a non-zero fine scroll, so the sliver exists. THE PRESENTED
        # camera, because that is the one the oracle evaluates -- gating on
        # cam_x lets the two disagree and the test then describes a frame that
        # is not on screen.
        for _ in range(200):
            s.hold(BUTTON_RIGHT, 1)
            if (s.u16("cam_shown_x") & 7) != 0:
                break
        self.assertNotEqual(s.u16("cam_shown_x") & 7, 0,
                            "needed a non-zero fine X scroll")
        self.assertEqual(oracle.check(s, 4)[:2], [],
                         "the ROM must be clean before the control")

        tx0 = s.u16("cam_shown_x") // 8
        wty = s.u16("cam_shown_y") // 8 + 10
        addr = ring_tile_address(tx0, wty)
        keep = s.nes.ppu.vram_read(addr)
        s.nes.ppu.vram_write(addr, (keep + 1) & 0xFF)
        bad = oracle.check(s, 4)
        s.nes.ppu.vram_write(addr, keep)
        self.assertNotEqual(
            bad, [],
            "corrupting the aliased column was not detected, yet its "
            "right-edge sliver is on screen -- the exemption is too wide")

    def test_a_fully_masked_column_is_still_exempt(self):
        """The other half: at fine scroll 0 the aliased column is entirely
        behind the mask and legitimately holds the incoming world column, which
        is the mechanism scrolling depends on. Flagging it would make the
        oracle fail on correct behaviour."""
        s = self.s
        oracle = EmulatedWorldNametableTiles(
            "test_every_displayed_tile_matches_the_map_on_every_map")
        for _ in range(200):
            s.hold(BUTTON_RIGHT, 1)
            if (s.u16("cam_shown_x") & 7) == 0:
                break
        self.assertEqual(s.u16("cam_shown_x") & 7, 0,
                         "needed fine X scroll 0 on the PRESENTED camera")

        tx0 = s.u16("cam_shown_x") // 8
        wty = s.u16("cam_shown_y") // 8 + 10
        addr = ring_tile_address(tx0, wty)
        keep = s.nes.ppu.vram_read(addr)
        s.nes.ppu.vram_write(addr, (keep + 1) & 0xFF)
        bad = oracle.check(s, 4)
        s.nes.ppu.vram_write(addr, keep)
        self.assertEqual(
            bad[:2], [],
            "a column entirely behind the 8-pixel mask was reported as a "
            "mismatch; it is concealed by design")

    def test_the_collision_helper_reads_the_collision_class(self):
        """A negative control on the long run's OWN helper.

        The stability test reported the player inside blocking terrain on every
        sample, because the helper read bits 2-4 (the TERRAIN class, non-zero
        for most metatiles) instead of bits 5-6. A helper that is wrong in that
        direction turns a clean run red; wrong in the other direction it would
        have hidden a real collision defect for the whole ten minutes.
        """
        s = self.s
        flags = s.addr("mt_flags")
        classes = set()
        for index in range(32):
            classes.add((s.prg(flags + index) >> 5) & 0x03)
        self.assertIn(0, classes,
                      "no metatile is open, so bits 5-6 are not the collision "
                      "class")
        self.assertTrue(classes <= {0, 1, 2},
                        f"collision classes {sorted(classes)} outside the "
                        f"documented 0 open / 1 solid / 2 water")


class EmulatedRendererInvariants(unittest.TestCase):
    """Assignment 007-F §6 and §8. The renderer invariants, and controls that
    prove each check can fail.

    §8 asks for negative controls on specific corruptions. Each test below
    injects exactly one and asserts the oracle reports it; the pair of
    masked-column tests in `EmulatedOracleNegativeControls` covers the
    right-edge sliver.
    """

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()
        for _ in range(4):
            self.s.press(BUTTON_A)
        if self.s.u8("demo_map") != 4:
            self.skipTest("could not select the large map")
        self.tiles = EmulatedWorldNametableTiles(
            "test_every_displayed_tile_matches_the_map_on_every_map")
        self.pal = EmulatedWorldAttributePalettes(
            "test_every_displayed_palette_region_matches_the_world")
        self.pal.s = self.s

    def settle(self):
        """Let the streamer catch up with the camera.

        THE ORACLES DESCRIBE THE PRESENTED FRAME, not the proposed one, so they
        read cam_shown. This waits for the cursors as well, so a test that
        wants a fully converged state gets one -- without it a check can land
        in the single frame between a camera crossing a boundary and the line
        being streamed, which is normal operation and not corruption.
        """
        s = self.s
        for _ in range(60):
            s.nes.run_frames(1)
            if (s.u8("player_step") == 0
                    and s.u16("cam_trow") == s.u16("str_row")
                    and s.u16("cam_tcol") == s.u16("str_col")):
                return
        raise AssertionError("the streamer never converged with the camera")

    # ------------------------------------------------ tile correctness (§6)
    def test_the_007f_reproduction_route_is_clean(self):
        """The exact route 007-F §3 specifies. It was reported as showing 8
        corrupt tile columns; that was an oracle fault, not a ROM fault -- the
        oracle compared against `cam_x`, one frame ahead of the display. With
        the committed camera it is clean, on this build and on the
        owner-tested baseline alike."""
        s = self.s
        for button, frames in ((BUTTON_RIGHT, 200), (BUTTON_DOWN, 200),
                               (BUTTON_LEFT, 200), (BUTTON_UP, 120)):
            s.hold(button, frames)
            s.release()
            self.assertEqual(
                self.tiles.check(s, 4)[:4], [],
                f"tile corruption after {frames} frames of travel")

    def test_every_axis_change_leaves_tiles_correct(self):
        """§8's 'stale tile data after a change of movement axis'. Eight
        transitions, checked after each."""
        s = self.s
        seq = (BUTTON_RIGHT, BUTTON_DOWN, BUTTON_RIGHT, BUTTON_UP,
               BUTTON_LEFT, BUTTON_DOWN, BUTTON_LEFT, BUTTON_UP)
        for button in seq:
            s.hold(button, 37)          # not a multiple of 8: ends mid-tile
            s.release()
            self.settle()
            self.assertEqual(self.tiles.check(s, 4)[:4], [],
                             "tiles wrong after an axis change")
            bad = [b for b in self.pal.check_displayed() if 15 < b[0] < 248]
            self.assertEqual(bad[:4], [],
                             "palettes wrong away from both edge regions "
                             "after an axis change")

    def test_a_scene_load_is_not_clobbered_by_an_ownership_rewrite(self):
        """A freshly drawn scene must survive its first frames untouched.

        `attr_track_owner` rewrites the contested quadrant when ownership
        changes. `str_ownnow` records what VRAM holds, and it is meaningless
        before any column has been staged -- so on the first frame after a
        scene load it compared against an uninitialised value, decided the
        owner had changed, and rewrote nine attribute bytes from the still
        zeroed `attr_stage`. Measured: 15 wrong palette fields per map and 9
        extra $2007 writes per scene load, on maps where no quadrant is even
        contested.

        `str_staged` now gates the rewrite, and `stream_prepare_scene` clears
        it. This test loads every map and checks the scene immediately.
        """
        s = self.s
        for map_id in range(5):
            # WALK FIRST. The defect needs prior streaming to have left
            # str_ownnow and attr_stage describing a column that the scene load
            # then replaces; without that the stale value happens to agree and
            # nothing is rewritten. A version of this test that switched maps
            # from rest passed against the unfixed ROM, which is the one thing
            # a regression test must not do.
            s.hold(BUTTON_RIGHT, 40)
            s.release()
            limit = 8
            while s.u8("demo_map") != map_id and limit:
                s.press(BUTTON_A)
                limit -= 1
            if s.u8("demo_map") != map_id:
                continue
            # The oracle must compare against THIS map's compiled data. Left at
            # the default it checked every map's screen against map 4 and
            # reported differences that were simply a different map.
            self.pal.MAP = map_id
            bad = [b for b in self.pal.check_displayed() if 15 < b[0] < 248]
            self.assertEqual(
                bad[:4], [],
                f"map {map_id}: {len(bad)} palette fields wrong immediately "
                f"after the scene load, away from both edge regions: "
                f"{bad[:4]}")
            self.assertEqual(
                self.tiles.check(s, map_id)[:4], [],
                f"map {map_id}: tiles wrong immediately after the scene load")

    # --------------------------------------------------- negative controls
    def corrupt(self, addr):
        keep = self.s.nes.ppu.vram_read(addr)
        self.s.nes.ppu.vram_write(addr, (keep + 1) & 0xFF)
        return keep

    def test_control_top_edge_partial_row(self):
        """A partially visible top row is still visible. Corrupting it must be
        detected."""
        s = self.s
        s.hold(BUTTON_DOWN, 100)
        s.release()
        self.settle()
        # Settling parks the player on the metatile grid, which leaves fine Y
        # at 0 and no partial row. Step until a partial row exists.
        for _ in range(16):
            if s.u16("cam_shown_y") & 7:
                break
            s.hold(BUTTON_DOWN, 1)
        self.assertNotEqual(s.u16("cam_shown_y") & 7, 0,
                            "needed a non-zero fine Y for a partial top row")
        ty = s.u16("cam_shown_y") // 8
        tx = s.u16("cam_shown_x") // 8 + 5
        keep = self.corrupt(ring_tile_address(tx, ty))
        bad = self.tiles.check(s, 4)
        s.nes.ppu.vram_write(ring_tile_address(tx, ty), keep)
        self.assertNotEqual(bad, [], "a corrupt partial TOP row was not seen")

    def test_control_bottom_edge_partial_row(self):
        s = self.s
        s.hold(BUTTON_DOWN, 100)
        s.release()
        self.settle()
        for _ in range(16):
            if s.u16("cam_shown_y") & 7:
                break
            s.hold(BUTTON_DOWN, 1)
        ty = s.u16("cam_shown_y") // 8 + 29
        tx = s.u16("cam_shown_x") // 8 + 5
        keep = self.corrupt(ring_tile_address(tx, ty))
        bad = self.tiles.check(s, 4)
        s.nes.ppu.vram_write(ring_tile_address(tx, ty), keep)
        self.assertNotEqual(bad, [],
                            "a corrupt partial BOTTOM row was not seen")

    def test_control_wrong_physical_nametable(self):
        """§8's 'incorrect physical nametable selection'. Corrupt the cell the
        OTHER nametable would supply for the same world row: if the oracle were
        reading the wrong nametable it would report that as the error, and if
        it reads the right one it must report nothing."""
        s = self.s
        s.hold(BUTTON_DOWN, 260)        # cross the row-30 boundary
        s.release()
        self.settle()
        ty = s.u16("cam_shown_y") // 8 + 4
        tx = s.u16("cam_shown_x") // 8 + 5
        right = ring_tile_address(tx, ty)
        other = right ^ 0x0800          # the same row in the other nametable
        keep = self.corrupt(other)
        quiet = self.tiles.check(s, 4)
        s.nes.ppu.vram_write(other, keep)
        self.assertEqual(
            quiet[:2], [],
            f"corrupting ${other:04X} was reported, so the oracle is reading "
            f"the wrong physical nametable (correct is ${right:04X})")
        keep = self.corrupt(right)
        loud = self.tiles.check(s, 4)
        s.nes.ppu.vram_write(right, keep)
        self.assertNotEqual(loud, [],
                            "corrupting the correct nametable was not seen")

    def test_control_attribute_ownership_overwrite(self):
        """§8's 'an attribute crossing overwriting correctly established
        ownership' -- the 007-E/F defect, as a control. Forcing the contested
        field to the other member must be detected by the palette oracle."""
        s = self.s
        # Travel until the contested quadrant is genuinely contested, i.e. the
        # oracle reports a seam at one edge.
        found = False
        for _ in range(300):
            s.hold(BUTTON_RIGHT, 1)
            if [b for b in self.pal.check_displayed() if b[0] <= 15
                    or b[0] >= 248]:
                found = True
                break
        if not found:
            self.skipTest("no contested quadrant reached")
        # The seam itself is approved; what must be detected is corruption
        # AWAY from the two edge regions.
        cam_x = s.u16("cam_shown_x")
        cam_y = s.u16("cam_shown_y")
        wtx, wty = cam_x // 8 + 12, cam_y // 8 + 12
        vcol, vrow = wtx % 32, wty % 60
        base = 0x23C0 if vrow < 30 else 0x2BC0
        addr = base + ((vrow % 30) // 4) * 8 + (vcol // 4)
        keep = self.corrupt(addr)
        bad = [b for b in self.pal.check_displayed() if 15 < b[0] < 248]
        s.nes.ppu.vram_write(addr, keep)
        self.assertNotEqual(
            bad, [],
            "a corrupted attribute byte in the middle of the screen was not "
            "detected, so the palette oracle's zeroes mean nothing")
