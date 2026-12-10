"""Emulated tests against the ISOLATED TEST BUILD, not the production ROM.

ASSIGNMENT 015-A SECTIONS 2 AND 4, closing M1-F gaps G1 and G3.

WHAT THIS FILE IS. `M1F_ASSESSMENT.md` found that two camera states have never
run, on any build, in four milestones:

  G1  no authored map scrolls on ONE axis only. Every one of the six is either
      16x15 (non-scrolling on both axes) or scrolls on both. So
      `stream_column`'s boundary guard has never run with `stream_row` unable
      to cross, and `stream_row`'s unguarded equivalent has never run with
      `stream_column` unable to cross.
  G3  no transition arrives at a clamped camera on a scrolling map. Five of
      the six arrivals are on non-scrolling maps and the sixth is mid-range at
      cam (16,136).

Neither is a defect. Both are UNQUALIFIED, which is a different claim, and
§2 of 015-A asks for the states to be exercised rather than reasoned about.

WHY A SEPARATE BUILD AND NOT A HIDDEN AUTHORED MAP. §2: "Test fixtures must be
compiled through a separate resource tree or isolated test build. Merely making
a fixture unreachable through ordinary gameplay is insufficient." So the
fixtures live in `tests/fixtures/axis-world`, `make axis-fixture` compiles them
with their own generated-asset and object directories, and the production ROM
is byte-identical across this entire addition. `support.AxisSession` boots the
result.

WHAT AN OBSERVATION HERE IS EVIDENCE ABOUT. The ENGINE, in a camera state no
authored map can reach. It is NOT evidence about the shipped game's content,
and no figure measured here may be quoted as a production measurement.

THE ORACLES ARE THE PRODUCTION ONES, unchanged: `displayed_palette_mismatches`
and `EmulatedWorldNametableTiles.check`, both of which read the compiled map
out of PRG and are independent of every piece of streamer state. A fixture
oracle that agreed with the streamer would prove nothing.

AND EACH FIXTURE'S DISCRIMINATION IS ASSERTED, NOT ASSUMED. M1-E-A is the
reason: on map 4 the clamped left-edge column is palette 0, the same value the
broken streaming path leaves behind, so an eight-pixel permanent artifact was
present and INVISIBLE there through 36,230-frame runs. Each class below first
asserts that the terrain at its clamp disagrees with palette 0.
"""
import unittest

import support

# THE MODULE, NOT ITS NAMES. `from test_emulated_world import ...` also binds
# every TestCase class defined there into THIS module's namespace, so unittest
# discovers each of them twice -- and `tools/gate_runner.py` reconciles its
# inventory as set algebra over test identifiers, where a duplicate is fatal.
# It ran 27 tests here instead of 22 before this was corrected.
import test_emulated_world as tew

displayed_palette_mismatches = tew.displayed_palette_mismatches
compiled_map_palettes = tew.compiled_map_palettes
tap_step = tew.tap_step
BUTTON_UP = tew.BUTTON_UP
BUTTON_DOWN = tew.BUTTON_DOWN
BUTTON_LEFT = tew.BUTTON_LEFT
BUTTON_RIGHT = tew.BUTTON_RIGHT

BLANK_PALETTE = 0       # what an out-of-map lookup leaves behind


def _hold(s, button, frames):
    s.nes.set_buttons(0, button)
    s.nes.run_frames(frames)
    s.nes.set_buttons(0, 0)
    s.nes.run_frames(4)


def _tile_mismatches(s, map_id):
    return tew.EmulatedWorldNametableTiles("check").check(s, map_id)


class _AxisClampCase:
    """Shared body for the two single-axis fixtures.

    NOT A TestCase. If it were, unittest would discover it and run its tests
    against MAP = None -- and the only way out would be a skip, which a gate
    run is not allowed to report. It is a mixin; the two concrete classes
    below bring in unittest.TestCase.

    MAP, the two buttons that travel the scrolling axis, and the name of the
    camera maximum are all that differ between them, so the assertions are
    written once.
    """

    MAP = None
    TOWARD = None           # the button that reaches the far clamp
    BACK = None             # its opposite
    AXIS = None             # "x" or "y"

    def setUp(self):
        support.require_axis_build()

    # ---------------------------------------------------------------- setup
    def _session(self):
        s = support.AxisSession()
        for _ in range(self.MAP):
            s.cycle_map()
        self.assertEqual(s.u8("demo_map"), self.MAP,
                         "the fixture ROM did not select the expected map")
        return s

    def _cam(self, s):
        return s.u16("cam_shown_x" if self.AXIS == "x" else "cam_shown_y")

    def _cam_max(self, s):
        return s.u16("cam_max_x" if self.AXIS == "x" else "cam_max_y")

    def _cam_other(self, s):
        return s.u16("cam_shown_y" if self.AXIS == "x" else "cam_shown_x")

    def _cam_max_other(self, s):
        return s.u16("cam_max_y" if self.AXIS == "x" else "cam_max_x")

    def _reach(self, s, button, expect):
        """Travel until the camera is AT `expect`, and assert it arrived.

        A route that stopped short would pass while never visiting the state
        under test -- `measure_clamp_guard.py` reported empty buckets instead
        of failing, and that is the mistake this assertion exists to prevent.
        """
        _hold(s, button, 620)
        self.assertEqual(
            self._cam(s), expect,
            f"the route did not reach camera {self.AXIS} = {expect}: "
            f"stopped at {self._cam(s)} (player metatile "
            f"{s.u8('player_mt_x')},{s.u8('player_mt_y')})")

    # ------------------------------------------------------- the axis itself
    def test_the_fixture_scrolls_on_exactly_one_axis(self):
        """G1's whole premise, asserted on the artifact rather than the JSON.

        `cam_max` is computed by `camera_init` from the compiled map's own
        dimensions, so this reads the engine's answer, not the author's
        intent.
        """
        s = self._session()
        self.assertGreater(self._cam_max(s), 0,
                           f"the {self.AXIS} axis must scroll")
        self.assertEqual(self._cam_max_other(s), 0,
                         "the OTHER axis must not scroll at all; this fixture "
                         "exists to make one axis immobile")

    # ------------------------------------------- the discrimination precondition
    def test_the_clamped_edge_disagrees_with_the_blank_palette(self):
        """THE GUARD AGAINST A VACUOUS FIXTURE, and it is not hypothetical.

        An out-of-map metatile lookup leaves palette 0. On map 4's eastern
        clamp the correct answer is also 0, so M1-E-A's defect was present and
        measured at zero mismatches there. This asserts that on this fixture
        the metatile line that the clamped boundary case aliases onto is NOT
        uniformly palette 0, which is what lets the tests below fail.
        """
        s = self._session()
        grid, mw, mh = compiled_map_palettes(s, self.MAP)
        self._reach(s, self.TOWARD, self._cam_max(s))
        cam = self._cam(s)
        if self.AXIS == "x":
            # The leftmost VISIBLE metatile column at the far clamp: the one
            # whose attribute quadrant the aliased off-map column shares.
            line = ((cam + 8) // 8) // 2
            values = [grid[(line, r)] for r in range(mh)]
            what = f"metatile column {line}"
        else:
            line = ((cam + 8) // 8) // 2
            values = [grid[(c, line)] for c in range(mw)]
            what = f"metatile row {line}"
        self.assertNotEqual(
            set(values), {BLANK_PALETTE},
            f"{what} is entirely palette {BLANK_PALETTE}; a stale blank "
            f"palette would be indistinguishable from the correct value and "
            f"this fixture would pass vacuously")

    # -------------------------------------------------------- the clamps
    def test_palettes_and_tiles_are_correct_at_the_far_clamp(self):
        s = self._session()
        self._reach(s, self.TOWARD, self._cam_max(s))
        self.assertEqual(
            displayed_palette_mismatches(s, self.MAP)[:6], [],
            "displayed palettes wrong at the far clamp")
        self.assertEqual(_tile_mismatches(s, self.MAP)[:4], [],
                         "displayed tiles wrong at the far clamp")

    def test_palettes_and_tiles_are_correct_at_the_near_clamp(self):
        """The zero clamp, which is the case nothing had examined either.

        Moving toward it the streamer stages world line c0 - 1, which is -1 at
        the clamp -- off the map in the other direction.
        """
        s = self._session()
        self._reach(s, self.BACK, 0)
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:6], [],
                         "displayed palettes wrong at the near clamp")
        self.assertEqual(_tile_mismatches(s, self.MAP)[:4], [],
                         "displayed tiles wrong at the near clamp")

    def test_continued_travel_into_both_clamps_changes_nothing(self):
        """A single pass proves little: M1-E-A's defect returned on every
        re-clamp and persisted while the camera stayed there."""
        s = self._session()
        self._reach(s, self.TOWARD, self._cam_max(s))
        _hold(s, self.TOWARD, 200)
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:4], [],
                         "wrong after continuing into the far clamp")
        s.nes.run_frames(120)
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:4], [],
                         "wrong after standing still at the far clamp")
        self._reach(s, self.BACK, 0)
        _hold(s, self.BACK, 200)
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:4], [],
                         "wrong after continuing into the near clamp")

    def test_recovery_and_re_entry(self):
        s = self._session()
        self._reach(s, self.TOWARD, self._cam_max(s))
        _hold(s, self.BACK, 200)
        self.assertLess(self._cam(s), self._cam_max(s),
                        "the camera should have left the clamp")
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:4], [],
                         "wrong after leaving the clamp")
        self._reach(s, self.TOWARD, self._cam_max(s))
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:4], [],
                         "wrong after re-clamping")

    def test_reversals_at_the_boundary(self):
        s = self._session()
        self._reach(s, self.TOWARD, self._cam_max(s))
        for _ in range(6):
            _hold(s, self.BACK, 10)
            _hold(s, self.TOWARD, 10)
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:4], [],
                         "wrong after repeated reversals at the boundary")

    def test_the_camera_matches_an_independently_computed_viewport(self):
        """§2: "Use independent expected-viewport calculations."

        The camera is recomputed here from the PLAYER's position and the
        COMPILED map's dimensions -- `cam = clamp(player_pixel - CAM_CENTRE,
        0, max(0, map_pixels - viewport))`, with CAM_CENTRE 120 and 112 from
        src/world/world.inc -- and compared with what the NMI published.
        Nothing in the computation reads `cam_max_x`, `cam_max_y` or any
        streamer state, so it cannot agree with the camera by construction.

        `player_pixel` IS THE METASPRITE'S TOP-LEFT, NOT ITS CENTRE, and
        getting that wrong is how this test first failed. The eight-pixel
        half-width correction is already folded into the constants: camera.s
        says "CAM_CENTRE_X is 120 rather than 128 because the player
        metasprite is 16 pixels wide and its centre is 8 pixels from its
        top-left". Adding 8 here applies it twice and reports a camera eight
        pixels off.
        """
        s = self._session()
        table = s.addr("world_map_table") + self.MAP * 2
        header = s.prg(table) | (s.prg(table + 1) << 8)
        w, h = s.prg(header + 4), s.prg(header + 5)
        for stage in ("at rest", "at the far clamp", "at the near clamp"):
            if stage == "at the far clamp":
                self._reach(s, self.TOWARD, self._cam_max(s))
            elif stage == "at the near clamp":
                self._reach(s, self.BACK, 0)
            px = s.u8("player_mt_x") * 16 + s.u8("player_off_x")
            py = s.u8("player_mt_y") * 16 + s.u8("player_off_y")
            want = (min(max(px - 120, 0), max(0, w * 16 - 256)),
                    min(max(py - 112, 0), max(0, h * 16 - 240)))
            got = (s.u16("cam_shown_x"), s.u16("cam_shown_y"))
            self.assertEqual(
                got, want,
                f"{stage}: the published camera is {got} and an independent "
                f"calculation from the player at "
                f"({s.u8('player_mt_x')},{s.u8('player_mt_y')}) on a "
                f"{w}x{h} map gives {want}")

    def test_animated_water_runs_on_this_fixture(self):
        """§2: "Animated water where appropriate."

        Both fixtures are mostly water, so the animation is part of what they
        render and a fixture that silently compiled the static baseline would
        be testing a different engine. R0 must visit more than one of the
        banks the ASSET COMPILER approved -- read from the generated
        WATER_PLAN, not from a literal, because the sequence 0, 8, 10, 12 is
        deliberately not an arithmetic progression.

        AND THE SYMBOL MUST BE PRESENT. `H.has`-style absence checks cannot
        tell "this build lacks the feature" from "I forgot to export it", and
        a water harness once passed with one check while verifying nothing
        because of exactly that.
        """
        defs = support.world_defs(support.AXIS_GEN)
        self.assertGreater(defs.get("WATER_FRAMES", 0), 1,
                           "this fixture compiled the static baseline")
        approved = {defs[f"WATER_BANK{i}"] for i in range(defs["WATER_FRAMES"])}
        s = self._session()
        seen = set()
        for _ in range(defs["WATER_PERIOD"] * defs["WATER_FRAMES"] + 8):
            s.nes.run_frames(1)
            seen.add(s.u8("mmc3_banks"))
        self.assertTrue(
            seen <= approved,
            f"R0 took banks {sorted(seen - approved)} that the asset compiler "
            f"did not approve; approved are {sorted(approved)}")
        self.assertGreater(
            len(seen), 1,
            f"R0 never changed: the animation is not running on this fixture "
            f"(stuck at {sorted(seen)})")

    def test_the_immobile_axis_never_moves_and_refuses_nothing(self):
        """The other half of G1.

        With one axis pinned at cam_max = 0 the streamer's cursor on that axis
        can never cross, and the queue must still never refuse a required
        operation. `str_qrefused` counts refusals whole -- `stream_queue_bytes`
        refuses a command rather than truncating it -- so a non-zero value here
        would mean the fixture's traffic does not fit the 84-byte budget.
        """
        s = self._session()
        self._reach(s, self.TOWARD, self._cam_max(s))
        self.assertEqual(self._cam_other(s), 0,
                         "the immobile axis moved")
        self.assertEqual(s.u16("str_overflow"), 0,
                         "a required VRAM operation was refused")
        self.assertLessEqual(s.u8("str_qpeak"), 84,
                             "the queue exceeded Q_BUDGET_WORLD")


class EmulatedSingleAxisHorizontalScroll(_AxisClampCase,
                                        unittest.TestCase):
    """The 32 x 15 corridor: cam_max_x = 256, cam_max_y = max(0, 240-240) = 0.

    `stream_column` crosses; `stream_row` cannot. Its river at columns 15-16 is
    palette 1, and at the eastern clamp the leftmost visible column is world
    column 16 -- water -- so a stale blank palette is visible there.
    """

    MAP = support.AXIS_CORRIDOR
    TOWARD = BUTTON_RIGHT
    BACK = BUTTON_LEFT
    AXIS = "x"


class EmulatedSingleAxisVerticalScroll(_AxisClampCase,
                                      unittest.TestCase):
    """The 16 x 30 shaft: cam_max_x = max(0, 256-256) = 0, cam_max_y = 240.

    `stream_row` crosses; `stream_column` cannot. THIS IS THE AXIS WITH NO
    BOUNDARY GUARD: `M1E_CLOSURE.md` §8.3 records that `stream_row`'s
    analogous out-of-map hazard is unaddressed by choice, because no
    consequence was reachable on authored data. Authored data had no
    vertical-only map, so this is the first build on which the question can be
    asked at all. Everything off the two-metatile walkable spine is water, so
    whichever nametable row the boundary case aliases onto, fourteen of its
    sixteen columns want palette 1.
    """

    MAP = support.AXIS_SHAFT
    TOWARD = BUTTON_DOWN
    BACK = BUTTON_UP
    AXIS = "y"


class EmulatedClampedArrivalTransition(unittest.TestCase):
    """G3: a transition that ARRIVES at a clamped camera on a scrolling map.

    `MAP_TRANSITIONS.md` and `M1D1_REPORT.md` qualify arrival on non-scrolling
    maps and one mid-range arrival at cam (16,136). Arrival AT a clamp is a
    different state: `load_scene` prepares the whole scene in forced blank
    through `stream_prepare_scene`, which carries its own out-of-map guard --
    the one M1-E-A found was missing from `stream_column` -- so the
    preparation path and the scrolling path reach the clamp by different code.
    Both fixtures' transitions land on one.
    """

    def setUp(self):
        support.require_axis_build()

    def _step_to(self, s, button, axis, target, budget=48):
        """Tap `button` until the player's `axis` metatile reaches `target`.

        BOUNDED RETRIES, NOT PER-STEP PROGRESS, and that distinction cost two
        failures before it was written this way. The first tap after an
        arrival only TURNS the player: the transition set the facing, and
        pressing the opposite direction reverses the facing without moving.
        A walker that asserts every tap advances therefore fails on its first
        tap. CLAUDE.md's rule is the general form of this -- a replayed walk
        retries a refused step within a bound and verifies ARRIVAL.
        """
        key = "player_mt_x" if axis == "x" else "player_mt_y"
        for _ in range(budget):
            if s.u8(key) == target:
                return
            tap_step(s, button)
        self.fail(f"did not reach {axis} = {target} within {budget} taps; "
                  f"stopped at ({s.u8('player_mt_x')},{s.u8('player_mt_y')})")

    def _to_shaft_south_clamp(self):
        """corridor (1,6) -> shaft (8,27), where cam_y clamps at 240.

        The route goes west along row 7 -- not row 6 -- and steps UP onto the
        trigger, so it cannot pass through the trigger on the way.
        """
        s = support.AxisSession()
        self._step_to(s, BUTTON_LEFT, "x", 1)
        self.assertEqual(s.u8("player_mt_y"), 7,
                         "the westward walk left row 7")
        tap_step(s, BUTTON_UP)
        s.wait_ready()
        return s

    def _to_corridor_east_clamp(self):
        """shaft (7,2) -> corridor (28,7), where cam_x clamps at 256."""
        s = self._to_shaft_south_clamp()
        self._step_to(s, BUTTON_UP, "y", 2)
        # The spine is two metatiles wide and the trigger is on column 7, so
        # the walk up column 8 passes it; one step west takes it.
        self.assertEqual(s.u8("player_mt_x"), 8)
        tap_step(s, BUTTON_LEFT)
        s.wait_ready()
        return s

    def test_arrival_in_the_shaft_is_at_the_southern_clamp(self):
        s = self._to_shaft_south_clamp()
        self.assertEqual(s.u8("demo_map"), support.AXIS_SHAFT,
                         "the transition did not fire")
        self.assertEqual((s.u8("player_mt_x"), s.u8("player_mt_y")), (8, 27),
                         "arrived on the wrong metatile")
        self.assertEqual(s.u16("cam_shown_y"), s.u16("cam_max_y"),
                         "the arrival was expected to clamp the camera")
        self.assertGreater(s.u16("cam_max_y"), 0,
                           "a clamped arrival on a NON-scrolling map is the "
                           "case already qualified; this needs a scrolling one")

    def test_the_scene_is_correct_on_a_clamped_arrival(self):
        """EVERY ITEM §4 LISTS, on the frame after the arrival.

        Player position and facing, camera position, nametable composition,
        attribute palettes, sprite composition, animation bank and scroll
        publication. They are one test because they describe one scene: a
        clamped arrival that got six of the seven right would still be a
        broken arrival.
        """
        s = self._to_shaft_south_clamp()
        shaft = support.AXIS_SHAFT

        # position and FACING. The transition authors `facing: down`, and
        # trans_apply must write it -- arriving on the right tile facing the
        # way you came is a defect the player sees immediately.
        self.assertEqual((s.u8("player_mt_x"), s.u8("player_mt_y")), (8, 27))
        self.assertEqual(s.u8("player_dir"), 0,
                         "arrived facing the wrong way; the record says down")

        # camera, clamped, and PUBLISHED. cam_shown is what the NMI gave the
        # PPU; cam_x is one frame ahead. A scene whose camera is right but
        # unpublished renders at the previous map's scroll.
        self.assertEqual(s.u16("cam_shown_y"), s.u16("cam_max_y"))
        self.assertEqual(s.u16("cam_shown_x"), 0)
        self.assertEqual(s.nes.ppu.fine_x, s.u16("cam_shown_x") & 7,
                         "the published fine X scroll does not match the "
                         "committed camera")

        # nametable and attributes, against the compiled map.
        self.assertEqual(displayed_palette_mismatches(s, shaft)[:6], [],
                         "displayed palettes wrong on a clamped arrival")
        self.assertEqual(_tile_mismatches(s, shaft)[:4], [],
                         "displayed tiles wrong on a clamped arrival")

        # SPRITE COMPOSITION. OAM slot 0 parked at $FF is what a scene looks
        # like before the metasprite reaches real OAM -- `load_scene` flushes
        # OAM before unblanking precisely so that the previous map's sprites
        # never appear for a frame. That defect was found by the owner
        # playing and passed a whole round of automated qualification.
        self.assertNotEqual(s.nes.ppu.oam[0], 0xFF,
                            "OAM slot 0 is still parked: the player "
                            "metasprite has not been composed")

        # ANIMATION BANK. The fixture is mostly water, so animated water is
        # running; R0 must hold one of the banks the asset compiler approved
        # rather than whatever the previous scene left.
        banks = set(support.world_defs(support.AXIS_GEN)[f"WATER_BANK{i}"]
                    for i in range(4))
        self.assertIn(s.u8("mmc3_banks"), banks,
                      f"R0 is {s.u8('mmc3_banks')}, not one of the approved "
                      f"water banks {sorted(banks)}")

        # rendering is actually on.
        self.assertTrue(s.nes.ppu.mask & 0x08,
                        "background rendering is off after the arrival")

    def test_scrolling_away_from_a_clamped_arrival_is_correct(self):
        """The arrival is prepared by `stream_prepare_scene`; the first move
        hands the same state to `stream_row`. A disagreement between the two
        would show here and nowhere else."""
        s = self._to_shaft_south_clamp()
        _hold(s, BUTTON_UP, 200)
        self.assertLess(s.u16("cam_shown_y"), s.u16("cam_max_y"),
                        "the camera should have left the clamp")
        self.assertEqual(
            displayed_palette_mismatches(s, support.AXIS_SHAFT)[:4], [],
            "wrong after scrolling away from a clamped arrival")

    def test_arrival_in_the_corridor_is_at_the_eastern_clamp(self):
        s = self._to_corridor_east_clamp()
        self.assertEqual(s.u8("demo_map"), support.AXIS_CORRIDOR,
                         "the return transition did not fire")
        self.assertEqual((s.u8("player_mt_x"), s.u8("player_mt_y")), (28, 7),
                         "arrived on the wrong metatile")
        self.assertEqual(s.u16("cam_shown_x"), s.u16("cam_max_x"),
                         "the arrival was expected to clamp the camera")
        self.assertEqual(
            displayed_palette_mismatches(s, support.AXIS_CORRIDOR)[:6], [],
            "displayed palettes wrong after a clamped arrival in X")
        self.assertEqual(
            _tile_mismatches(s, support.AXIS_CORRIDOR)[:4], [],
            "displayed tiles wrong after a clamped arrival in X")

    def test_both_arrivals_clamp_a_DIFFERENT_axis(self):
        """Stated as a test because the pair is the point.

        One arrival clamps Y on a map that cannot scroll in X; the other
        clamps X on a map that cannot scroll in Y. A single fixture would have
        qualified one axis and left the gap open on the other.
        """
        s = self._to_shaft_south_clamp()
        self.assertEqual(s.u16("cam_shown_y"), s.u16("cam_max_y"))
        self.assertEqual(s.u16("cam_max_x"), 0)
        s = self._to_corridor_east_clamp()
        self.assertEqual(s.u16("cam_shown_x"), s.u16("cam_max_x"))
        self.assertEqual(s.u16("cam_max_y"), 0)


class EmulatedAxisFixtureIsolation(unittest.TestCase):
    """The isolation §2 requires, asserted on the two artifacts.

    A fixture that leaked into the production ROM would be a content change to
    an owner-accepted artifact, so this is checked rather than trusted.
    """

    def setUp(self):
        support.require_axis_build()
        support.require_world_build()

    def test_the_two_roms_are_different_artifacts(self):
        import hashlib
        a = hashlib.sha256(support.AXIS_ROM.read_bytes()).hexdigest()
        b = hashlib.sha256(support.WORLD_ROM.read_bytes()).hexdigest()
        self.assertNotEqual(a, b, "the fixture build produced the production "
                                  "ROM; the overrides are not taking effect")

    def test_the_production_rom_has_no_single_axis_map(self):
        """G1 RESTATED AS AN ASSERTION ON THE SHIPPED DATA.

        This is the gap. If a later authored map ever scrolls on one axis
        only, this fails -- and that is the signal that the fixture's coverage
        has become production coverage and the assessment needs revisiting.
        """
        s = support.WorldSession()
        count = support.world_defs()["WORLD_MAP_COUNT"]
        self.assertGreater(count, 0)
        single = []
        for map_id in range(count):
            table = s.addr("world_map_table") + map_id * 2
            header = s.prg(table) | (s.prg(table + 1) << 8)
            w, h = s.prg(header + 4), s.prg(header + 5)
            sx, sy = max(0, w * 16 - 256), max(0, h * 16 - 240)
            if (sx > 0) != (sy > 0):
                single.append((map_id, w, h, sx, sy))
        self.assertEqual(
            single, [],
            f"an authored map now scrolls on one axis only: {single}. "
            f"M1F_ASSESSMENT.md §2 and the axis fixtures are predicated on "
            f"there being none")

    def test_the_fixture_build_covers_both_single_axis_cases(self):
        s = support.AxisSession()
        count = support.world_defs(support.AXIS_GEN)["WORLD_MAP_COUNT"]
        self.assertEqual(count, 2, "the fixture set should be two maps")
        seen = set()
        for _ in range(count):
            sx, sy = s.u16("cam_max_x"), s.u16("cam_max_y")
            seen.add((sx > 0, sy > 0))
            s.cycle_map()
        self.assertEqual(seen, {(True, False), (False, True)},
                         f"the fixture set does not cover both single-axis "
                         f"cases: {sorted(seen)}")


if __name__ == "__main__":
    unittest.main()


class EmulatedCapacityLimits(unittest.TestCase):
    """The 60 x 128 capacity fixture: the row-addressing limit, qualified.

    ASSIGNMENT 015-A SECTION 6. The architect asked whether the engine really
    supports the 255-row dimension the compiler advertised, and directed that
    255-row support not be advertised "unless the addressing mechanism
    supports it and qualification proves it". IT DOES NOT SUPPORT 255.

    Every map-row lookup -- `world_render_row` in renderer.s,
    `player_terrain_at` in player.s and four sites in stream.s -- computes the
    row-pointer table offset as:

            lda <row>
            asl a
            tay
            lda (ptr), y

    The `asl` is on the 8-bit accumulator with the carry DISCARDED and
    `(ptr),y` reaches 256 bytes, so exactly 128 two-byte entries are
    addressable and row 128 would alias onto row 0. Each site bounds-checks
    the row against `map_height` BEFORE the lookup, which rejects rows past
    the end of the map but does nothing about aliasing -- a 200-row map would
    have rendered and collided rows 128-199 as rows 0-71. The cap in
    config/engine-demo.json is now 128, and this fixture is what makes that a
    QUALIFIED number rather than an asserted one.

    ROW 127 USES OFFSETS 254 AND 255: the last two that exist. Its terrain is
    wall, palette 2, where row 0 is water at palette 1 -- so if the addressing
    aliased, the oracle would read row 0's palette where the compiled map says
    row 127's. Uniform terrain at both ends would hide exactly the defect this
    fixture exists to exclude.

    AND THE COORDINATES ARE PAST 8 BITS ON BOTH AXES: 960 x 2048 world pixels,
    cam_max (704, 1808). Every authored map tops out at 1024 x 960 and only
    one of them exceeds 255 on either axis at all.
    """

    MAP = support.CAP_MAP_ID
    LAST_ROW = 127

    def setUp(self):
        support.require_capacity_build()

    def test_the_fixture_is_at_the_row_limit(self):
        s = support.CapacitySession()
        self.assertEqual(s.u8("map_height"), self.LAST_ROW + 1,
                         "the fixture is no longer at the row-addressing "
                         "limit, so it no longer qualifies it")
        self.assertEqual(s.u8("map_width"), 60)

    def test_both_camera_maxima_exceed_eight_bits(self):
        """§6's second half: coordinates beyond an 8-bit pixel position.

        A fixture inside 255 on either axis would exercise none of the 16-bit
        coordinate arithmetic.
        """
        s = support.CapacitySession()
        self.assertEqual((s.u16("cam_max_x"), s.u16("cam_max_y")), (704, 1808))
        for name in ("cam_max_x", "cam_max_y"):
            self.assertGreater(s.u16(name), 255,
                               f"{name} fits in 8 bits; this fixture exists "
                               f"to exceed that")

    def test_the_last_addressable_row_is_not_row_zero(self):
        """THE ALIASING TEST, and the fixture's reason for existing.

        Walk to row 127 and compare the displayed palettes against the
        compiled map. Row 127 is wall and row 0 is water, so an aliased lookup
        shows as a palette mismatch rather than as nothing.
        """
        s = support.CapacitySession()
        grid, _mw, mh = compiled_map_palettes(s, self.MAP)
        self.assertEqual(mh, self.LAST_ROW + 1)
        # The discrimination precondition, asserted before the walk.
        top = {grid[(c, 0)] for c in range(_mw)}
        bottom = {grid[(c, self.LAST_ROW)] for c in range(_mw)}
        self.assertNotEqual(
            top, bottom,
            f"row 0 is {sorted(top)} and row {self.LAST_ROW} is "
            f"{sorted(bottom)}; if they matched, an aliased row lookup would "
            f"be invisible and this test would pass vacuously")
        _hold(s, BUTTON_DOWN, 1100)
        self.assertEqual(s.u8("player_mt_y"), self.LAST_ROW,
                         "the walk did not reach the last row")
        self.assertEqual(s.u16("cam_shown_y"), s.u16("cam_max_y"),
                         "the camera should be at its southern clamp")
        self.assertEqual(
            displayed_palette_mismatches(s, self.MAP)[:6], [],
            f"displayed palettes wrong at row {self.LAST_ROW}, the last row "
            f"an 8-bit row index can reach")
        self.assertEqual(
            _tile_mismatches(s, self.MAP)[:4], [],
            f"displayed tiles wrong at row {self.LAST_ROW}")

    def test_returning_to_row_zero_is_correct(self):
        """The other end of the same table, after the full traverse.

        2,048 world pixels in each direction, which is where a 16-bit
        coordinate defect would show.
        """
        s = support.CapacitySession()
        _hold(s, BUTTON_DOWN, 1100)
        _hold(s, BUTTON_UP, 2200)
        self.assertEqual(s.u8("player_mt_y"), 0)
        self.assertEqual(s.u16("cam_shown_y"), 0)
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:6], [],
                         "displayed palettes wrong back at row 0")
        self.assertEqual(_tile_mismatches(s, self.MAP)[:4], [],
                         "displayed tiles wrong back at row 0")

    def test_both_horizontal_clamps_on_a_sixty_wide_map(self):
        s = support.CapacitySession()
        _hold(s, BUTTON_RIGHT, 600)
        self.assertEqual(s.u16("cam_shown_x"), s.u16("cam_max_x"),
                         "did not reach the eastern clamp")
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:6], [],
                         "displayed palettes wrong at the eastern clamp")
        _hold(s, BUTTON_LEFT, 1300)
        self.assertEqual(s.u16("cam_shown_x"), 0,
                         "did not reach the western clamp")
        self.assertEqual(displayed_palette_mismatches(s, self.MAP)[:6], [],
                         "displayed palettes wrong at the western clamp")

    def test_nothing_is_refused_on_the_largest_map_the_engine_supports(self):
        s = support.CapacitySession()
        _hold(s, BUTTON_DOWN, 1100)
        _hold(s, BUTTON_RIGHT, 600)
        self.assertEqual(s.u16("str_overflow"), 0,
                         "a required VRAM operation was refused on the "
                         "capacity fixture")
        self.assertLessEqual(s.u8("str_qpeak"), 84,
                             "the queue exceeded Q_BUDGET_WORLD")
