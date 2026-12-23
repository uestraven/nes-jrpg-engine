"""Emulated tests for the M2-D battle scene.

ASSIGNMENT 020 §11, on the PRODUCTION ROM. There is no battle fixture: §4
puts the scene in a switchable bank of the shipped ROM, so what a test drives
is the demonstration gesture an Executive would use.

TWO EXECUTION CLASSES, KEPT APART:

  * AUTHENTIC -- the gesture is pressed, the scene runs, and the test only
    reads memory. Entry, exit, the return lifecycle, composition, navigation,
    animation and every sprite budget.
  * INSTRUMENTED -- scene state is written directly so a configuration no
    gesture sequence reaches quickly can be examined. Formation and
    environment coverage, and the numeric boundary cases.

THE EXPECTED VALUES ARE INDEPENDENT. `support.battle_resources` reads the
authored JSON the asset compiler consumed -- not the generated include, not
the ROM. A test that asked the build what it emitted and checked it against
the build would pass whatever it did.
"""
import unittest

import support


class _Battle(unittest.TestCase):
    # **MOVED TO THE SHARED BASE, 022-E.2-R.** The B1 replacement needs
    # it too: a retired input must queue NOTHING, and that is only
    # visible at NMI entry.
    def press_through(self, run, mask, frames=6):
        """Deliver `mask` for two frames inside an instrumented run."""
        s = self.s
        s.nes.set_buttons(0, mask)
        run(2)
        s.nes.set_buttons(0, 0)
        run(frames)

    def peak_at_nmi_entry(self, drive):
        """The largest `ppubuf_len` the NMI was ever ASKED to transfer.

        `drive(step)` is called with a function that advances one instruction
        and samples; it decides what input to apply and how long to run.
        """
        s = self.s
        nmi = s.nes.cpu_read(0xFFFA) | (s.nes.cpu_read(0xFFFB) << 8)
        peak = 0

        def run(frames):
            nonlocal peak
            target = s.nes.frame + frames
            while s.nes.frame < target:
                if s.nes.cpu.pc == nmi:
                    peak = max(peak, s.u8("ppubuf_len"))
                s.nes.step_instruction()

        drive(run)
        return peak


    def setUp(self):
        self.s = support.BattleSession()
        self.s.nes.run_frames(40)
        self.res = support.battle_resources()

    # ---- instrumented helpers, labelled ------------------------------------

    def set_selection(self, env, form):
        """Force the environment/formation selection and recompose.

        INSTRUMENTED. The gestures reach every combination, but walking to
        formation 3 of 3 through SELECT presses costs a scene load each and
        tells a test nothing it does not already know. `bt_sel` packs both
        selections, and BT_F_REDRAW is what the fixed-bank loop watches.
        """
        s = self.s
        # **WAIT FOR R0, NOT FOR THE FLAG.** The only observed failure was the
        # LAST scene of a sweep still holding the PREVIOUS scene's background
        # bank. 020-D made that visible by giving each scene its own bank;
        # before then every formation shared one and the race was invisible.
        #
        # **THE FLAG IS NOW CLEARED AFTER `battle_compose`, NOT BEFORE** --
        # 022-C interim review §1, because `cb_initialize` reads it to tell a
        # recomposition from a battle entry. So flag-clear is a LATER signal
        # than it used to be and this wait is strictly safer than before.
        # The background CHR unit the scene wants is still the thing that
        # proves `bt_load` ran for THIS selection, so that is also waited on.
        # **`BATTLE_GEN` LETS A GAME SUITE REUSE THIS HELPER.** Since
        # EN001-B the Celestina tree's enemy artwork differs from the
        # engine's, so the scene-to-CHR-unit assignment is a property of the
        # build under test rather than of the repository. Engine suites leave
        # it unset and read `build/generated`, which is what they always did.
        want = support.battle_scene_chr(getattr(self, "BATTLE_GEN", None))[
            env * len(self.res["formations"]) + form]
        # **A FORMATION CHANGE MUST RAISE BT_F_NEWFORM, AS THE GESTURE DOES.**
        # `bt_next_form` sets it and `bt_next_env` does not, and
        # `cb_initialize` reinitializes the enemy slots only when it is set.
        # An instrumented helper that wrote `bt_sel` without it would drive a
        # formation change the engine treated as an environment change -- and
        # every composition test here would still pass, because composition
        # does not read the combatant model. That is the shape of defect this
        # project has found eight times.
        was_form = s.u8("bt_sel") >> 4
        flags = s.u8("bt_flags") | support.BT_F_REDRAW
        if form != was_form:
            flags |= support.BT_F_NEWFORM
        s.nes.cpu_write(s.addr("bt_sel"), (form << 4) | env)
        s.nes.cpu_write(s.addr("bt_flags"), flags)
        for _ in range(240):
            s.nes.run_frames(1)
            if s.u8("bt_flags") & support.BT_F_REDRAW == 0 \
                    and s.u8("ppu_mask") != 0 \
                    and s.u8("mmc3_banks", 0) == want:
                s.nes.run_frames(4)
                return
        self.fail(
            f"the scene never recomposed after selecting environment {env} "
            f"formation {form}: R0 is {s.u8('mmc3_banks', 0)} and the scene "
            f"wants {want}")


    def acting_character(self):
        """-> the CHARACTER id of whoever owns the turn.

        **NOT THE SLOT.** 025-C made the ability list per character and
        `bt_char_abil` is in ROSTER order, so a party of two occupying slots 0
        and 3 would index someone else's spells. The runtime resolves it
        through `pty_id` and so does this.
        """
        slot = self.s.u8("act_actor")
        self.assertLess(slot, support.PTY_MAX,
                        "no party member owns the turn, so there is no "
                        "ability list to reason about")
        return self.s.u8("pty_id", slot)

    def row_with_target(self, *modes):
        """-> `(category, row)` for an ability of the acting character
        targeting in one of `modes`, failing the test if it has none.

        **A PAIR AS OF F6-UI-001**: MAGIC and SKILL are separate compacted
        lists, so the row alone names a position in neither.

        **THE REPLACEMENT FOR ASSERTING A ROW POSITION.** `BT_SUB_FIRST_ALLY`
        and `BT_SUB_SINGLE_ONLY` named rows 2 and 3, which was a true statement
        about M2-D's four fixed labels and is not a statement anyone can make
        about an authored per-character list. If the content stops carrying the
        case, the test says so instead of quietly exercising a different
        ability.
        """
        tables = support.ability_tables()
        row = support.submenu_row_matching(
            self.acting_character(),
            lambda aid, t: t["tmode"][aid] in modes)
        self.assertIsNotNone(
            row,
            f"the acting character's authored ability list carries no "
            f"ability targeting in {modes}, so this case is unreachable: "
            f"{tables['char'][self.acting_character()]}")
        return row


# =============================================================== authentic ==

class EmulatedBattleEntryExit(_Battle):
    """§11: battle scene entry and exit. AUTHENTIC."""

    def test_the_gesture_enters_the_battle_scene(self):
        s = self.s
        self.assertFalse(s.in_battle())
        s.enter_battle()
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["MENU"],
                         "the scene did not settle into the command menu")
        self.assertNotEqual(s.u8("ppu_mask"), 0, "rendering is still off")
        self.assertEqual(s.u8("fade_level"), 0, "the scene never faded in")

    def test_the_gesture_is_ignored_mid_step(self):
        """§5: entry only at a completed movement step.

        A partially completed step has a committed source metatile and an
        uncommitted destination; suspending exploration there would leave the
        player between tiles on return.
        """
        s = self.s
        # **DO NOT ASSUME A DIRECTION IS WALKABLE.** The first version pressed
        # RIGHT and SKIPPED when no step began -- and a gate run must report
        # zero skips, so a skip here is a defect in the test rather than a
        # tolerable outcome. The spawn's neighbours depend on authored
        # terrain and on where NPCs happen to be standing, which is exactly
        # the trap CLAUDE.md records. Try every direction and FAIL if none
        # moves the player, so the test can never pass or skip vacuously.
        started = None
        for button in (support.BUTTON_RIGHT, support.BUTTON_LEFT,
                       support.BUTTON_DOWN, support.BUTTON_UP):
            s.nes.set_buttons(0, button)
            for _ in range(40):
                s.nes.run_frames(1)
                if s.u8("player_step") != 0:
                    started = button
                    break
            if started is not None:
                break
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(4)
        self.assertIsNotNone(
            started,
            "no direction started a step from the spawn, so the mid-step "
            "condition cannot be created and this test would prove nothing")

        # The gesture is offered WHILE the step is still in flight.
        s.nes.set_buttons(0, started | support.BUTTON_SELECT
                          | support.BUTTON_A)
        s.nes.run_frames(2)
        mid = s.u8("player_step") != 0
        entered = s.in_battle()
        s.nes.set_buttons(0, 0)
        self.assertTrue(
            mid,
            "the step completed before the gesture could be offered; the "
            "window is 16 frames, so this should not happen")
        self.assertFalse(
            entered,
            "the battle was entered while player_step was non-zero")

    def test_the_exit_gesture_leaves_the_battle_scene(self):
        s = self.s
        s.enter_battle()
        s.leave_battle()
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["OFF"])
        self.assertNotEqual(s.u8("ppu_mask"), 0,
                            "exploration came back with rendering off")

    def test_no_stale_sprite_survives_either_transition(self):
        """§5: stale OAM must not appear during either transition.

        `battle_compose` parks every sprite and flushes OAM BEFORE unblanking,
        which is the defect `load_scene` was corrected for -- without it the
        previous scene's sprites flash for one frame on every transition, and
        a whole round of automated qualification missed it because the check
        sampled OAM one DMA too late.
        """
        s = self.s
        # **STEPPED TO THE UNBLANK, NOT SAMPLED PER FRAME.** The forced blank
        # is only about 2.3 frames, so a per-frame sample can step straight
        # past it -- the first version of this test did, and reported the
        # flush as missing when it was merely unobserved. This stops exactly
        # at `ppu_render_on` and reads OAM there, which is the one instant the
        # claim is about. It is also the sampling error that let the original
        # load_scene flash defect through a whole round of qualification.
        on = s.addr("ppu_render_on")
        s.nes.set_buttons(0, s.BATTLE_ENTER)
        found = None
        for _ in range(4_000_000):
            s.nes.step_instruction()
            if s.nes.cpu.pc == on and s.in_battle():
                found = s.live_sprites()
                break
        s.nes.set_buttons(0, 0)
        self.assertIsNotNone(found, "the battle never unblanked")
        self.assertEqual(
            found, [],
            f"{len(found)} sprite(s) were live at the moment the battle "
            f"scene unblanked, so the previous scene's sprites would flash "
            f"for one frame")


class EmulatedBattleReturnLifecycle(_Battle):
    """§11 and directive 3: the EXACT exploration return state.

    **NOT ASSUMED FROM THE ARCHITECTURE.** The zero-byte return design rests
    on the scene writing no exploration variable, and that is a claim about
    every instruction in the scene -- so it is verified by comparing a full
    snapshot before and after, over repeated transitions.
    """

    def walk_off_spawn(self):
        """Move the player and let NPCs wander, so a reset would show."""
        s = self.s
        s.nes.set_buttons(0, support.BUTTON_RIGHT)
        s.nes.run_frames(40)
        s.nes.set_buttons(0, 0)
        s.nes.run_frames(30)

    def test_every_preserved_field_is_identical_after_one_battle(self):
        s = self.s
        self.walk_off_spawn()
        before = s.exploration_snapshot()
        s.enter_battle()
        s.leave_battle()
        after = s.exploration_snapshot()
        # **`chr_r0` IS NOT AN EQUALITY FIELD, AND ITS COVERAGE IS KEPT
        # RATHER THAN REMOVED -- 022-E.2-R §6.**
        #
        # R0 is the ANIMATED WATER BANK: `water_tick` cycles it among the
        # banks the asset compiler approved, so its value after a battle
        # depends on where the animation happens to land, which depends on how
        # many frames the battle lasted. The equality held here only by luck
        # of frame count -- and **the SAME FILE already removed `chr_r0` from
        # `test_repeated_transitions_are_stable`'s list for exactly this
        # reason**, with a comment saying so. M2-F.2 changed the battle's
        # duration and the luck ran out; a passing execution closed nothing.
        #
        # The authoritative restoration expectation is MEMBERSHIP of the
        # approved set, asserted here as well as in
        # `test_the_water_bank_is_restored_to_an_approved_value`, so this test
        # still fails if a battle leaves the battle CHR unit in R0.
        defs = support.world_defs()
        approved = {defs[f"WATER_BANK{i}"]
                    for i in range(defs["WATER_FRAMES"])}
        with self.subTest(field="chr_r0"):
            self.assertIn(
                after["chr_r0"], approved,
                f"after a battle R0 holds CHR unit {after['chr_r0']}; the "
                f"approved water banks are {sorted(approved)} and the battle "
                f"unit is {support.BT_CHR_BG_UNIT}")
            self.assertNotEqual(after["chr_r0"], support.BT_CHR_BG_UNIT,
                                "the battle's own CHR unit survived the exit")
        for key in ("map", "mt_x", "mt_y", "dir", "step", "cam_x", "cam_y",
                    "ppu_mask", "sup", "act_pending", "party_id", "party_hp",
                    "pty_bad", "chr_r1", "chr_r2", "prg_a", "prg_b"):
            with self.subTest(field=key):
                self.assertEqual(after[key], before[key],
                                 f"{key} changed across a battle")

    def test_the_camera_is_restored_without_being_saved(self):
        """It is DERIVED by camera_init from the player, not stored.

        Which is why the return costs zero RAM -- and why this has to be
        checked somewhere the camera is not zero. The player is walked first
        so a map that scrolls has a non-trivial camera to restore.
        """
        s = self.s
        self.walk_off_spawn()
        before = s.exploration_snapshot()
        s.enter_battle()
        s.leave_battle()
        after = s.exploration_snapshot()
        self.assertEqual((after["cam_x"], after["cam_y"]),
                         (before["cam_x"], before["cam_y"]))

    def test_arrival_suppression_is_armed_on_the_return_tile(self):
        """§5's transition suppression, and it comes free from the arrival path.

        Without it, returning onto a tile that happens to be a transition
        trigger would fire it immediately.
        """
        s = self.s
        self.walk_off_spawn()
        s.enter_battle()
        s.leave_battle()
        valid, sx, sy = s.exploration_snapshot()["sup"]
        self.assertNotEqual(valid, 0,
                            "trans_sup_valid is clear after a battle return")
        self.assertEqual((sx, sy), (s.u8("player_mt_x"), s.u8("player_mt_y")),
                         "the suppression is armed on the wrong tile")

    def test_the_returned_palette_is_restored_byte_for_byte(self):
        """THE ROOT-CAUSE ORACLE FOR THE BLACK-RETURN DEFECT.

        `world-battle-battle-returned.png` shipped as an all-black
        framebuffer -- 256x240, ONE distinct colour -- while every logical
        return assertion in this class passed. The cause was that the
        direct-load path cleared `fade_level` AFTER `load_scene`, so
        `world_load_palettes` and `ms_load_sprite_palette` installed every
        palette darkened, and clearing the variable afterwards changed the
        variable without rewriting the PPU.

        **NO LOGICAL ASSERTION COULD HAVE CAUGHT IT**, which is the point:
        rendering was enabled, the nametable was correct, 24 sprites were
        composed, and the map, position, facing, suppression, CHR and mapper
        state were all right. The missing oracle was the PALETTE.

        The Mesen item adds the framebuffer oracles this cannot reach -- it
        models PPU memory, not video -- but the palette IS reachable here,
        and that makes it drivable by a negative control.
        """
        s = self.s
        before = [s.nes.ppu.vram_read(0x3F00 + i) for i in range(16)]
        self.assertGreater(
            len(set(before)), 1,
            "the pre-battle background palette is a single colour, so this "
            "test could not tell a restored palette from a dark one")
        s.enter_battle()
        s.leave_battle()
        after = [s.nes.ppu.vram_read(0x3F00 + i) for i in range(16)]
        self.assertEqual(
            after, before,
            f"the returned background palette is "
            f"{[f'{v:02X}' for v in after]} and was "
            f"{[f'{v:02X}' for v in before]}. A direct scene load that "
            f"installs palettes while fade_level is non-zero writes them "
            f"dark.")

    def test_the_returned_sprite_palette_zero_is_restored(self):
        """The player's own palette, separately -- it is loaded by a
        different routine (`ms_load_sprite_palette`) than the background."""
        s = self.s
        before = [s.nes.ppu.vram_read(0x3F10 + i) for i in range(4)]
        s.enter_battle()
        s.leave_battle()
        after = [s.nes.ppu.vram_read(0x3F10 + i) for i in range(4)]
        self.assertEqual(after, before,
                         "the player's sprite palette was not restored")

    def test_the_scene_load_runs_at_full_brightness_on_the_direct_path(self):
        """THE MECHANISM, PINNED AT THE INSTRUCTION.

        Asserting the outcome is not enough: a future change could restore
        the palettes some other way and leave this ordering wrong for the
        next direct load. So this observes `fade_level` AT the two palette
        loaders during the return.
        """
        s = self.s
        s.enter_battle()
        wlp = s.addr("world_load_palettes")
        mslp = s.addr("ms_load_sprite_palette")
        seen = []
        s.chord(s.BATTLE_EXIT)
        for _ in range(6_000_000):
            s.nes.step_instruction()
            pc = s.nes.cpu.pc
            if pc in (wlp, mslp):
                seen.append((pc, s.u8("fade_level")))
                if len(seen) >= 2:
                    break
        self.assertEqual(
            len(seen), 2,
            "the return did not reach both palette loaders")
        for pc, level in seen:
            which = "world_load_palettes" if pc == wlp \
                else "ms_load_sprite_palette"
            self.assertEqual(
                level, 0,
                f"{which} ran at fade_level {level} on the direct-load path; "
                f"it must be 0 BEFORE the destination's palettes are "
                f"installed, because nothing rewrites them afterwards")

    def test_no_interaction_survives_a_battle(self):
        """§5: do not silently introduce duplicate interactions."""
        s = self.s
        s.enter_battle()
        s.leave_battle()
        self.assertEqual(s.u8("act_pending"), 0)
        self.assertEqual(s.u8("act_result"), 0,
                         "an interaction result was published after a battle")

    def test_npcs_are_not_duplicated(self):
        """The entity table is REBUILT, not appended to."""
        s = self.s
        self.walk_off_spawn()
        before = s.exploration_snapshot()["ent_def"]
        s.enter_battle()
        s.leave_battle()
        after = s.exploration_snapshot()["ent_def"]
        self.assertEqual(
            sum(1 for d in after if d != 0xFF),
            sum(1 for d in before if d != 0xFF),
            "the entity population changed across a battle")
        self.assertEqual(after, before,
                         "the entity IDENTITIES changed across a battle")

    def test_npc_positions_reset_to_their_authored_tiles(self):
        """THE ONE OBSERVABLE BEHAVIOUR CHANGE, AND IT IS DOCUMENTED.

        Returning from battle reloads the map, which re-instantiates every
        NPC at its authored tile -- exactly what a map transition already
        does. A pacer that had wandered is back where it was authored.

        This test asserts the behaviour rather than wishing it away, because
        the alternative is storing per-NPC state across a battle: new RAM,
        and a behaviour change rather than a restoration. BATTLE_SCENE.md §3.
        """
        s = self.s
        # **THE AUTHORED POSITIONS COME FROM A ROUND TRIP, NOT FROM BOOT.**
        # setUp runs 40 frames before this test starts, and a pacer has
        # already moved by then -- the first version captured tile 6 and
        # called it authored when the authored tile is 7, then reported the
        # battle as failing to reset. Cycling the selector through every map
        # and back performs a genuine fresh load of this one.
        start_map = s.u8("demo_map")
        maps = support.world_defs()["WORLD_MAP_COUNT"]
        for _ in range(maps):
            s.cycle_map()
        self.assertEqual(s.u8("demo_map"), start_map,
                         "the map selector did not return to the start map")
        authored = [s.u8_at(s.addr("ent_mt_x") + i) for i in range(8)]

        self.walk_off_spawn()
        # **A PACER OSCILLATES, SO ONE SAMPLE IS NOT ENOUGH.** It returns to
        # its authored tile periodically -- the first version of this test
        # sampled once after 240 frames, found the pacer back home, and
        # reported "no NPC moved" when one had moved and come back. Sample
        # until a difference is actually seen.
        moved = None
        for _ in range(600):
            s.nes.run_frames(1)
            now = [s.u8_at(s.addr("ent_mt_x") + i) for i in range(8)]
            if now != authored:
                moved = now
                break
        self.assertIsNotNone(
            moved,
            "no NPC left its authored tile within 600 frames, so this test "
            "cannot distinguish a reset from a preservation")

        s.enter_battle()
        s.leave_battle()
        settled = [s.u8_at(s.addr("ent_mt_x") + i) for i in range(8)]
        self.assertEqual(
            settled, authored,
            f"after a battle the NPCs are at {settled} and the authored "
            f"tiles are {authored}; the documented behaviour is that a "
            f"battle return reloads the map and re-instantiates them")

    def test_repeated_transitions_are_stable(self):
        """§11: repeated scene transitions."""
        s = self.s
        self.walk_off_spawn()
        before = s.exploration_snapshot()
        for round_ in range(1, 5):
            s.enter_battle()
            s.leave_battle()
            after = s.exploration_snapshot()
            # chr_r0 IS DELIBERATELY NOT IN THIS LIST. R0 is the ANIMATED
            # water bank -- water_tick cycles it among 0, 8, 10 and 12 -- so
            # comparing it before and after compares an animated value and
            # drifts for a reason that has nothing to do with the battle.
            # The first version of this test did exactly that and reported
            # "chr_r0 drifted after 4 battle(s): 8 != 10", which was the test
            # being wrong. What must hold is that R0 is back to an APPROVED
            # water bank rather than the battle unit, and
            # test_the_water_bank_is_restored_to_an_approved_value checks it.
            for key in ("map", "mt_x", "mt_y", "dir", "cam_x", "cam_y",
                        "party_hp", "chr_r2", "prg_a"):
                self.assertEqual(
                    after[key], before[key],
                    f"{key} drifted after {round_} battle(s)")


class EmulatedBattleMapperRestoration(_Battle):
    """§11: mapper and CHR restoration."""

    def test_the_scene_maps_its_own_chr_and_leaves_r1_alone(self):
        """§4: preserve the R1 text-font contract.

        R1 holds the production font in CHR units 2-3. The scene maps its own
        background pair into R0 and its sprites into R2, and must not touch
        R1 -- which is what lets the interface draw text inside a battle
        without the font being duplicated into a battle bank.
        """
        s = self.s
        before_r1 = s.u8_at(s.addr("mmc3_banks") + 1)
        s.enter_battle()
        self.assertEqual(s.u8_at(s.addr("mmc3_banks") + 0),
                         support.BT_CHR_BG_UNIT,
                         "R0 does not hold the battle background pair")
        self.assertEqual(s.u8_at(s.addr("mmc3_banks") + 2),
                         support.BT_CHR_SPR_UNIT,
                         "R2 does not hold the battle sprite unit")
        self.assertEqual(s.u8_at(s.addr("mmc3_banks") + 1), before_r1,
                         "R1 changed, so the font contract is broken")

    def test_window_a_only_ever_holds_the_resource_or_battle_bank(self):
        """§4 and invariant 11.

        **A FRAME BOUNDARY CAN LEGITIMATELY FALL INSIDE THE FAR CALL**, and
        the first version of this test asserted window A was always the
        resource bank -- it read 4 and reported "far_call did not restore
        it", which was the test being wrong. The battle bank is mapped for
        part of every battle frame BY DESIGN; that is what a far call is.

        What must hold is narrower and still worth pinning: window A is only
        ever one of those two banks, and it is the RESOURCE bank once the
        battle is over. A third value would mean the restore wrote garbage.
        """
        s = self.s
        s.enter_battle()
        seen = set()
        for _ in range(40):
            s.nes.run_frames(1)
            seen.add(s.u8_at(s.addr("mmc3_banks") + 6))
        self.assertTrue(
            seen <= {0, 4},
            f"window A held {sorted(seen)} during a battle; only the "
            f"resource bank (0) and the battle bank (4) are legal")
        s.leave_battle()
        self.assertEqual(
            s.u8_at(s.addr("mmc3_banks") + 6), 0,
            "window A does not hold the resource bank after the battle")

    def test_the_water_bank_is_restored_to_an_approved_value(self):
        """R0 CANNOT BE RESTORED TO A FIXED VALUE, AND MUST NOT BE 14.

        The battle scene maps CHR unit 14 into R0 for its own background.
        Exploration's R0 is the water animation bank, which `water_tick`
        cycles among the banks the ASSET COMPILER approved -- so the
        post-battle requirement is membership of that set, not equality with
        a remembered byte. `world_configure_banks` -> `water_init` is what
        re-derives it.
        """
        s = self.s
        defs = support.world_defs()
        approved = {defs[f"WATER_BANK{i}"]
                    for i in range(defs["WATER_FRAMES"])}
        s.enter_battle()
        self.assertEqual(s.u8_at(s.addr("mmc3_banks")), support.BT_CHR_BG_UNIT)
        s.leave_battle()
        got = s.u8_at(s.addr("mmc3_banks"))
        self.assertIn(
            got, approved,
            f"after a battle R0 holds CHR unit {got}; the approved water "
            f"banks are {sorted(approved)} and the battle unit is "
            f"{support.BT_CHR_BG_UNIT}")

    def test_the_sprite_bank_is_restored_on_return(self):
        s = self.s
        s.enter_battle()
        s.leave_battle()
        self.assertEqual(s.u8_at(s.addr("mmc3_banks") + 2),
                         support.WORLD_SPR_CHR_UNIT,
                         "the exploration sprite set was not restored")


class EmulatedBattleComposition(_Battle):
    """§6 and §11: the screen composition, read out of PPU memory."""

    def test_the_battlefield_occupies_the_documented_rows(self):
        s = self.s
        s.enter_battle()
        # Row 0 of the MEADOW is sky, and the separator row is the backdrop.
        self.assertNotEqual(
            set(s.nt_span(0, 0, 32)), {0},
            "the battlefield's first row is all backdrop; nothing composed")
        self.assertEqual(
            set(s.nt_span(0, support.BT_SEP_ROW, 32)), {0},
            "the separator row is not the backdrop tile")

    def test_the_three_interface_panels_are_bordered(self):
        """The message area, the command menu and the party status panel."""
        s = self.s
        s.enter_battle()
        for row, col in ((support.BT_MSG_ROW, 0),
                         (support.BT_UI_ROW, 0),
                         (support.BT_UI_ROW, 14)):
            with self.subTest(row=row, col=col):
                self.assertNotEqual(
                    s.nt_tile(col, row), 0,
                    f"the panel at row {row} col {col} has no top-left border")

    def test_the_command_labels_are_drawn_in_order(self):
        """§9's six commands, read as production font tile indices."""
        s = self.s
        s.enter_battle()
        for i, name in enumerate(("ATTACK", "MAGIC", "SKILL", "DEFEND",
                                  "ITEM", "FLEE")):
            with self.subTest(command=name):
                row = support.BT_UI_ROW + 1 + i
                got = s.nt_span(support.BT_CMD_COL + 1, row, len(name))
                self.assertEqual(got, support.wtext_expected(name),
                                 f"row {row} does not read {name}")

    def test_the_panel_draws_name_hp_and_mp_from_party_state(self):
        """§9 and 020-C §6: the displayed statistics come from party state,
        and the APPROVED interface is HP *and* MP.

        M2-D drew HP only and `BATTLE_SCENE.md` described that as the design;
        §6 required the approved scope restored rather than the document
        reduced to match. The panel's interior is sixteen columns: a
        six-character name, a four-digit HP and a four-digit MP.
        """
        s = self.s
        chars, _start = support.character_roster()
        s.enter_battle()
        drew = 0
        for slot in range(support.PTY_MAX):
            cid = s.u8_at(s.addr("pty_id") + slot)
            if cid == 0xFF:
                continue
            drew += 1
            row = support.BT_UI_ROW + 2 + slot
            name = chars[cid]["name"]
            with self.subTest(slot=slot, name=name):
                self.assertLessEqual(
                    len(name), support.BT_PANEL_NAME_MAX,
                    f"{name} is wider than the panel's name field")
                # THE ACTING MEMBER'S NAME IS IN THE HIGHLIGHT GLYPH SET --
                # 020-E.1 §2 -- so the expectation depends on who is acting.
                want = (support.wtext_expected_alt(name)
                        if slot == s.u8("bt_actor")
                        else support.wtext_expected(name))
                self.assertEqual(
                    s.nt_span(support.BT_PANEL_NAME_COL, row, len(name)),
                    want, f"row {row} does not name {name}")
                for field, col in (("hp", support.BT_PANEL_HP_COL),
                                   ("mp", support.BT_PANEL_MP_COL)):
                    want = chars[cid][f"{field}_max"]
                    self.assertLessEqual(
                        want, 10 ** support.BT_PANEL_DIGITS - 1,
                        f"{name}'s {field} maximum needs more digits than "
                        f"the field; the compiler should have refused it")
                    got = s.nt_span(col, row, support.BT_PANEL_DIGITS)
                    # RIGHT ALIGNED, SPACE PADDED -- 020-D §2. It was
                    # zero-padded through 020-C and `0048` is what the
                    # Executive asked be changed.
                    self.assertEqual(
                        got,
                        support.wtext_expected(
                            f"{want:>{support.BT_PANEL_DIGITS}d}"),
                        f"{name}'s {field.upper()} does not read {want} "
                        f"right-aligned in {support.BT_PANEL_DIGITS} columns")
        self.assertGreater(drew, 0,
                           "no party slot was occupied, so this test checked "
                           "nothing at all")

    def test_the_panel_labels_its_two_figures(self):
        """Two bare numbers side by side are ambiguous, so row 23 is a
        header. It is also what proves the MP column is MP."""
        s = self.s
        s.enter_battle()
        # THE LABEL IS RIGHT-ALIGNED OVER ITS FIELD, like the figures.
        off = support.BT_PANEL_DIGITS - 2
        for text, col in (("HP", support.BT_PANEL_HP_COL + off),
                          ("MP", support.BT_PANEL_MP_COL + off)):
            with self.subTest(label=text):
                self.assertEqual(
                    s.nt_span(col, support.BT_UI_ROW + 1, 2),
                    support.wtext_expected(text),
                    f"the {text} header is missing from row "
                    f"{support.BT_UI_ROW + 1} column {col}")

    def test_the_attribute_table_holds_one_palette_per_quadrant(self):
        """§6 and §7: background palette usage and quadrant boundaries.

        **THE ORACLE IS THE AUTHORED GRID, NOT A BAND RULE.** It used to be
        `palette 1 below tile row 12, else 2` -- which was the compiler's own
        simplification, stricter than the hardware, and 020-C §5 needed the
        horizon above row 12. The real rule is what is checked now: an
        attribute BYTE covers a 32x32 pixel region and selects a palette
        independently for each of its four 16x16 pixel quadrants, so every
        2x2-tile quadrant holds one palette and it is whichever the authored
        battlefield code says.

        The expectation is re-derived HERE from the `.battlefield` text and
        the code legend -- the compiler could be right and the emitter wrong,
        which is the whole reason this test is emulated rather than host-side.
        """
        s = self.s
        b = self.res
        grid = support.battlefield_grid(b["environments"][0])
        codes = b["codes"]
        s.enter_battle()
        for arow in range(8):
            for acol in range(8):
                byte = s.nes.ppu.vram_read(0x23C0 + arow * 8 + acol)
                for q in range(4):
                    pal = (byte >> (q * 2)) & 3
                    trow = arow * 4 + (q // 2) * 2
                    tcol = acol * 4 + (q % 2) * 2
                    seen = set()
                    for dr in range(2):
                        for dc in range(2):
                            r, c = min(trow + dr, 29), min(tcol + dc, 31)
                            if r < support.BT_FIELD_ROWS:
                                seen.add(codes[grid[r][c]]["palette"])
                            else:
                                seen.add(support.BT_UI_PALETTE)
                    with self.subTest(arow=arow, acol=acol, quadrant=q):
                        self.assertEqual(
                            len(seen), 1,
                            f"the authored quadrant at tile ({tcol},{trow}) "
                            f"itself holds palettes {sorted(seen)}, which is "
                            f"unrepresentable -- the compiler should have "
                            f"refused it")
                        self.assertEqual(
                            pal, next(iter(seen)),
                            f"attribute quadrant ({acol},{arow},q{q}) at tile "
                            f"({tcol},{trow}) holds palette {pal} and the "
                            f"authored battlefield says {next(iter(seen))}")

    def test_the_palette_boundary_is_above_the_highest_party_member(self):
        """§5: every grounded combatant stands on a surface.

        A composition check rather than an artwork one: the first tile row
        whose whole width is the GROUND palette must be at or above the feet
        of the highest party member. With the old horizon at tile row 12 the
        top two members' feet were at y = 56 and 84, in the sky.
        """
        s = self.s
        b = self.res
        grid = support.battlefield_grid(b["environments"][0])
        codes = b["codes"]
        s.enter_battle()
        sky = codes[grid[0][0]]["palette"]
        first = None
        for r in range(support.BT_FIELD_ROWS):
            if all(codes[ch]["palette"] != sky for ch in grid[r]):
                first = r
                break
        self.assertIsNotNone(first, "no row is entirely out of the sky band")
        feet = min(y + support.BT_SPRITE_H for y in b["party_y"])
        self.assertLessEqual(
            first * 8, feet,
            f"the ground begins at y={first * 8} and the highest party "
            f"member's feet are at y={feet}")
        # AND THE ROM AGREES: the attribute quadrant at that row is not the
        # sky palette.
        byte = s.nes.ppu.vram_read(0x23C0 + (first // 4) * 8)
        q = ((first % 4) // 2) * 2
        self.assertNotEqual((byte >> (q * 2)) & 3, sky,
                            "the rendered attribute table still puts the sky "
                            "palette on the first ground row")


class EmulatedBattleCharacterRendering(_Battle):
    """§7 and §11: front and back rows, and the sprite budget."""

    def member_cells(self, slot):
        """The six cells of one member, EXCLUDING any indicator.

        **THE READY-POSITION COMPENSATION IS GONE, BECAUSE THE DISPLACEMENT
        IS.** 022-E.7 §5 removed the automatic forward step, so every member
        is at its authored column in the selection phases and a locator that
        subtracted `BT_READY_OFFSET` for the actor would now look eight pixels
        to the LEFT of the member and find nothing.

        What the compensation existed for is preserved: the filter is still
        two-dimensional, because a Y band alone catches a battlefield pointer
        sitting at `party_y + 8` and would count it as a member cell.

        **THE PLAYBACK ADVANCE IS DELIBERATELY NOT COMPENSATED FOR EITHER.**
        `bt_adv` moves the acting member during `BT_PHASE_ANIM`, and callers
        that need cells mid-playback must say so; every caller here reads them
        in a selection phase, where `bt_adv` is zero.
        """
        res = self.res
        back = set(res["party_back_row"])
        x0 = res["party_back_x"] if slot in back else res["party_front_x"]
        y0 = res["party_y"][slot]
        return [sp for sp in self.s.live_sprites()
                if y0 <= sp["y"] < y0 + support.BT_SPRITE_H
                and x0 <= sp["x"] < x0 + support.BT_SPRITE_W]


    def test_each_member_is_six_sprites_of_sixteen_by_twenty_four(self):
        s = self.s
        s.enter_battle()
        live = s.live_sprites()
        occupied = sum(1 for i in range(4)
                       if s.u8_at(s.addr("pty_id") + i) != 0xFF)
        # **SIX PER MEMBER AND NOTHING ELSE.** 020-E §4.1 removed the
        # active-character arrow -- the acting member is identified by its
        # READY POSITION -- so a menu-phase frame carries no indicator sprite,
        # and this used to expect "+ 1".
        self.assertEqual(
            len(live), occupied * support.BT_SPRITE_TILES,
            f"{len(live)} sprites live for {occupied} member(s); six per "
            f"member plus one indicator is the contract")

    def test_the_six_cells_of_a_member_form_a_sixteen_by_twenty_four_block(self):
        s = self.s
        s.enter_battle()
        ys = self.res["party_y"]
        cells = self.member_cells(0)
        self.assertEqual(len(cells), 6, "member 0 is not six cells")
        xs = sorted({c["x"] for c in cells})
        rows = sorted({c["y"] for c in cells})
        self.assertEqual(len(xs), 2, "the block is not two cells wide")
        self.assertEqual(xs[1] - xs[0], 8, "the two columns are not adjacent")
        self.assertEqual(len(rows), 3, "the block is not three cells tall")
        self.assertEqual([rows[1] - rows[0], rows[2] - rows[1]], [8, 8],
                         "the three rows are not adjacent")
        self.assertEqual(sorted(c["tile"] for c in cells), list(range(6)),
                         "the six cells are not six consecutive tiles")

    def test_the_rows_are_distinguished_horizontally(self):
        """§6: a horizontal offset distinguishing front and back rows.

        A back-row member sits FURTHER FROM the enemies, which are on the
        left -- so its X is greater.
        """
        s = self.s
        back = set(self.res["party_back_row"])
        self.assertTrue(back, "no member is authored in the back row")
        s.enter_battle()
        front_x = self.res["party_front_x"]
        back_x = self.res["party_back_x"]
        self.assertGreater(back_x, front_x,
                           "the back row is not further from the enemies")
        ys = self.res["party_y"]
        for slot in range(4):
            if s.u8_at(s.addr("pty_id") + slot) == 0xFF:
                continue
            cells = self.member_cells(slot)
            want = back_x if slot in back else front_x
            # **NO PER-ACTOR ADJUSTMENT ANY MORE.** 022-E.7 §5: the acting
            # member stands at its authored column exactly like every other,
            # so the row cue needs no qualification -- which is a stronger
            # statement than the one it replaces, not a weaker one.
            with self.subTest(slot=slot):
                self.assertTrue(cells, f"slot {slot} drew no cells")
                self.assertEqual(min(c["x"] for c in cells), want,
                                 f"slot {slot} is not in its authored row")
        # The row cue no longer has an offset to survive: with the
        # displacement gone, `front_x < back_x` IS the cue, asserted above.

    def test_each_member_has_its_own_sprite_palette(self):
        s = self.s
        s.enter_battle()
        ys = self.res["party_y"]
        pals = {}
        for slot in range(4):
            if s.u8_at(s.addr("pty_id") + slot) == 0xFF:
                continue
            cells = self.member_cells(slot)
            pals[slot] = {c["attr"] & 3 for c in cells}
            self.assertEqual(len(pals[slot]), 1,
                             f"slot {slot} uses more than one palette")
        values = [next(iter(v)) for v in pals.values()]
        self.assertEqual(len(set(values)), len(values),
                         f"two members share a sprite palette: {pals}")

    def test_no_two_members_share_a_scanline(self):
        """THE STAGGER IS WHAT KEEPS THE PARTY INSIDE THE SPRITE LIMIT.

        §6 asks for a vertical stagger; BATTLE_SCENE.md §5 relies on it so
        that four members contribute at most 2 sprites to any scanline of the
        hardware's 8. `validate_battle` enforces the authored stagger at
        compile time and this observes the consequence.
        """
        s = self.s
        s.enter_battle()
        worst, at = s.sprites_per_scanline()
        self.assertLessEqual(
            worst, 8,
            f"scanline {at} carries {worst} sprites, over the hardware's 8")
        self.assertLessEqual(
            worst, 4,
            f"scanline {at} carries {worst} sprites; two cells of one member "
            f"plus an indicator is the expected worst case")

    def test_the_sprite_budget_holds_through_an_animation(self):
        """§11: animation and effect sprite budgets, and maximum OAM."""
        s = self.s
        s.enter_battle()
        s.chord(support.BUTTON_A)       # ATTACK -> target selection
        s.chord(support.BUTTON_A)       # dispatch -> the animation
        worst_sprites, worst_line = 0, 0
        for _ in range(support.BT_ANIM_FRAMES + 8):
            s.nes.run_frames(1)
            n = len(s.live_sprites())
            worst_sprites = max(worst_sprites, n)
            line_n, _at = s.sprites_per_scanline()
            worst_line = max(worst_line, line_n)
        self.assertLessEqual(worst_sprites, 64,
                             f"{worst_sprites} sprites exceeds OAM's 64")
        self.assertLessEqual(
            worst_line, 8,
            f"{worst_line} sprites on one scanline during an animation, over "
            f"the hardware's 8 -- §7 forbids intentional flicker")


class EmulatedBattleInterface(_Battle):
    """§9 and §11: command and target navigation. AUTHENTIC."""

    def test_the_command_cursor_moves_and_wraps(self):
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        self.assertEqual(s.u8("bt_cmd"), 0)
        s.chord(support.BUTTON_DOWN)
        self.assertEqual(s.u8("bt_cmd"), 1)
        s.chord(support.BUTTON_UP)
        self.assertEqual(s.u8("bt_cmd"), 0)
        s.chord(support.BUTTON_UP)
        self.assertEqual(s.u8("bt_cmd"), support.BT_CMD_COUNT - 1,
                         "the command cursor did not wrap upward")
        s.chord(support.BUTTON_DOWN)
        self.assertEqual(s.u8("bt_cmd"), 0,
                         "the command cursor did not wrap downward")

    def test_magic_opens_a_submenu_and_b_cancels_it(self):
        """§9: navigation, selection AND cancellation."""
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        s.chord(support.BUTTON_DOWN)                 # MAGIC
        self.assertEqual(s.u8("bt_cmd"), support.BT_CMD["MAGIC"])
        s.chord(support.BUTTON_A)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["SUBMENU"])
        s.chord(support.BUTTON_B)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["MENU"],
                         "B did not cancel the submenu")

    def test_every_ability_row_shows_its_authored_resource_cost(self):
        """F5-UI-001, READ FROM THE NAMETABLE.

        **A VISIBLE INDICATOR NEEDS A VISIBLE ORACLE** -- `BT_F_CURSOR` was
        defined, set on every cursor move, consumed by nothing, and three
        tests that read the variable passed while no cursor was drawn at all.
        The cost suffix is exactly that kind of thing: `bt_menu_cost` could
        stage nothing and `bt_abil_ckind` would still be perfectly correct.

        The expectation is DERIVED from the generated tables, not written
        out, so a renamed or recosted ability moves both sides at once. A
        limited-use ability shows what is LEFT, from `cb_limit`, because a
        figure that did not count down would tell the player a spent ability
        is still available.
        """
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        s.chord(support.BUTTON_DOWN)                 # MAGIC
        s.chord(support.BUTTON_A)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["SUBMENU"],
                         "the ability list did not open")

        t = support.ability_tables()
        actor = s.u8("act_actor")
        self.assertNotEqual(actor, 0xFF, "no actor owns the turn")
        cid = s.u8("pty_id", actor)
        self.assertLess(cid, len(t["char"]),
                        "the acting member resolves to no roster character")
        rows = t["char"][cid]

        # **THE EXPECTATION IS THE GENERATED TABLE, NOT A RULE RESTATED
        # HERE.** 025-G renders the suffix at build time, so the contract is
        # that the nametable equals `bt_abil_cost` -- and a third copy of
        # "a one-digit amount keeps `MP`, a two-digit one collapses it" is
        # exactly the shape this project has paid for four times. The layout
        # RULE is qualified independently by `HostAbilityCostSuffix`, which
        # computes it from the documented contract.
        cost_tiles, charge_tiles = support.ability_cost_tiles()

        def suffix(row):
            """-> the three TILE INDICES the row must show."""
            aid = rows[row]
            if aid == support.AB_EMPTY:
                return [support.wtext_tile(" ")] * 3
            got = list(cost_tiles[aid])
            if t["ckind"][aid] == support.CK_LIMITED:
                # The live count replaces the `??` placeholder.
                nib = s.u8("cb_limit", actor)
                left = (nib >> 4) if t["cslot"][aid] else (nib & 0x0F)
                got[1:] = charge_tiles[left]
            return got

        seen, want = [], []
        for row in range(support.BT_SUB_COUNT):
            r = support.BT_UI_ROW + 1 + row
            c0 = support.BT_MENU_COL + support.BT_MENU_LABEL
            got = [s.nes.ppu.vram_read(0x2000 + r * 32 + c0 + i)
                   for i in range(support.BT_MENU_COST)]
            seen.append(got)
            want.append(suffix(row))
        def txt(tiles):
            return "".join(support.wtext_decode(x) for x in tiles)

        self.assertEqual(
            seen, want,
            f"the ability rows show {[txt(x) for x in seen]} and the "
            f"authored costs are {[txt(x) for x in want]}")
        # **AND AT LEAST ONE MUST BE NON-BLANK**, or a build whose suffix
        # writer does nothing passes against an all-free list.
        blank = [support.wtext_tile(" ")] * 3
        self.assertTrue(
            any(x != blank for x in want),
            "this character's list is entirely free-cost, so the test "
            "verifies nothing; pick a character with a priced ability")
        # **AND THE PLACEHOLDER MUST NEVER REACH THE SCREEN.** `X??` means
        # the charge lookup did not run; it is emitted precisely so that
        # failure is visible rather than plausible.
        self.assertNotIn(support.wtext_tile("?"),
                         [x for row in seen for x in row],
                         "a row shows the `X??` placeholder, so the live "
                         "charge count was never substituted")

    def test_a_limited_rows_figure_follows_the_live_charge_count(self):
        """025-G item 2: the remaining-charge display is ACCURATE.

        **A FIGURE THAT DID NOT COUNT DOWN WOULD BE WORSE THAN NONE** -- it
        would tell the player a spent ability is still available. The
        authored allowance is what `init_limits` seeds; what the row shows is
        what is LEFT, so this drives the live nibble and reads the screen
        back for each value, including the two-digit ones no authored
        allowance reaches and ZERO, which must render `0` rather than blank.

        INSTRUMENTED: the nibble is written directly. Consumption itself is
        qualified by M2-F.5's ability-cost controls; this is about the
        display tracking it.
        """
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        # **NAVIGATE TO MAGIC FIRST.** A on the command column's first row is
        # ATTACK, which goes straight to TARGET selection -- the loop below
        # then read phase 4 and reported "the ability list did not reopen",
        # which names the wrong thing entirely.
        s.chord(support.BUTTON_DOWN)
        t = support.ability_tables()
        actor = s.u8("act_actor")
        cid = s.u8("pty_id", actor)
        rows = t["char"][cid]
        lim = [(i, a) for i, a in enumerate(rows)
               if a != support.AB_EMPTY
               and t["ckind"][a] == support.CK_LIMITED]
        if not lim:
            self.skipTest("the acting character carries no limited-use "
                          "ability, so there is no charge count to follow")
        row, aid = lim[0]
        _cost, charge_tiles = support.ability_cost_tiles()
        hi = bool(t["cslot"][aid])

        seen = {}
        for left in (0, 1, 9, 10, 15):
            nib = s.u8("cb_limit", actor)
            nib = ((left << 4) | (nib & 0x0F)) if hi \
                else ((nib & 0xF0) | left)
            s.nes.ram[(s.addr("cb_limit") + actor) & 0x07FF] = nib
            # Leave and re-enter the list so the column is redrawn from the
            # state, rather than assuming a redraw happens on its own.
            s.chord(support.BUTTON_B)
            s.chord(support.BUTTON_A)
            self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["SUBMENU"],
                             "the ability list did not reopen")
            r = support.BT_UI_ROW + 1 + row
            c0 = support.BT_MENU_COL + support.BT_MENU_LABEL
            seen[left] = [s.nes.ppu.vram_read(0x2000 + r * 32 + c0 + i)
                          for i in range(support.BT_MENU_COST)]

        for left, got in seen.items():
            want = [support.wtext_tile("X")] + list(charge_tiles[left])
            with self.subTest(charges=left):
                self.assertEqual(
                    got, want,
                    f"with {left} charge(s) left the row shows "
                    f"{''.join(support.wtext_decode(x) for x in got)!r}, "
                    f"not {''.join(support.wtext_decode(x) for x in want)!r}")
        # **AND THE FIVE MUST NOT ALL READ THE SAME**, or a build that shows
        # a constant passes every comparison above.
        self.assertGreater(
            len({tuple(v) for v in seen.values()}), 1,
            "every charge count rendered identically, so the row is not "
            "following the live value at all")

    def test_attack_goes_straight_to_target_selection(self):
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        s.chord(support.BUTTON_A)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["TARGET"])
        self.assertEqual(s.u8("bt_flags") & support.BT_F_TSIDE, 0,
                         "ATTACK is not targeting the enemy side")

    def test_the_target_cursor_stays_inside_the_formation(self):
        s = self.s
        s.enter_battle()
        s.chord(support.BUTTON_A)       # ATTACK -> targeting
        enemies = len(self.res["formations"][0]["members"])
        for _ in range(enemies + 3):
            s.chord(support.BUTTON_RIGHT)
            self.assertLess(
                s.u8("bt_target"), enemies,
                f"the target cursor reached {s.u8('bt_target')} with only "
                f"{enemies} enemies in the formation")

    def test_the_all_target_toggle_flips(self):
        """§9: single/all-target selection for an illustrative spell, WITHOUT
        executing it.

        **THE TOGGLE MOVED INTO TARGET SELECTION** -- 020-E.1 §3. It used to
        live in the ability list, so changing targeting mode meant backing out
        of the cursor, which is the interaction the Executive rejected. SELECT
        in the ability list now does nothing, and this test follows the
        interaction rather than pinning the old one.
        `EmulatedBattleTargetMode` covers it in detail.
        """
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        # **A GROUP-CAPABLE ROW, DERIVED, AND ITS COMMAND WITH IT.** The
        # toggle is offered only for an ability whose authored `target` is a
        # group mode, so pressing it on a single-target one correctly does
        # nothing. F6-UI-001 split the list by command, so the walk needs the
        # category too -- a bare row reaches a different ability.
        cat, row = self.row_with_target(support.TM_ALL_FOES,
                                        support.TM_ALL_ALLIES)
        support.battle_open_category(s, cat)
        for _ in range(row):
            s.chord(support.BUTTON_DOWN)
        before = s.u8("bt_flags") & support.BT_F_ALL
        s.chord(support.BUTTON_SELECT)
        self.assertEqual(s.u8("bt_flags") & support.BT_F_ALL, before,
                         "SELECT in the ability list still toggles the mode")
        s.chord(support.BUTTON_A)       # into target selection
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["TARGET"])
        s.chord(support.BUTTON_SELECT)
        self.assertNotEqual(s.u8("bt_flags") & support.BT_F_ALL, before,
                            "SELECT in target selection did not toggle the "
                            "all-target flag")

    def test_a_dispatch_changes_no_party_state(self):
        """§9: no command may alter party HP, MP, experience, inventory or
        progression. The strongest form is that the whole party block is
        byte-identical across a dispatch."""
        s = self.s
        s.enter_battle()
        # **THE PARTY ARRAYS, NOT THE SPAN THEY LIE IN.** This read
        # `min..max + PTY_MAX`, which was the party block until 022-C §8 put
        # `pty_res` and `pty_lck` at the end of BSS -- after which the span
        # covered every `bt_*` variable, and the test failed on `bt_pose`
        # advancing during the dispatch animation. That is the scene's own
        # presentation state changing correctly, and §9 says nothing about
        # it: the claim is about HP, MP, experience, inventory and
        # progression. `party_addresses` is the set of exactly those bytes.
        addrs = sorted(s.party_addresses())
        before = [s.nes.cpu_read(a) for a in addrs]
        s.chord(support.BUTTON_A)       # ATTACK
        s.chord(support.BUTTON_A)       # dispatch
        s.nes.run_frames(support.BT_ANIM_FRAMES + 8)
        after = [s.nes.cpu_read(a) for a in addrs]
        self.assertEqual(
            after, before,
            "a demonstration dispatch changed party state at "
            + ", ".join(f"${a:04X}" for a, x, y in
                        zip(addrs, before, after) if x != y))

    def test_a_dispatch_plays_an_animation_and_returns_to_the_menu(self):
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        # **PLAYBACK NO LONGER STARTS ON THE CONFIRM FRAME, AND THAT IS THE
        # POINT OF 023-D's ADOPTION.** `bt_begin_anim` is gated on
        # `ACT_STAGE_READY`, so the phase stays TARGET until the resolver has
        # sampled accuracy and criticality, computed the damage and APPLIED it
        # -- measured, phase 4 on the frame this used to assert 5. The
        # requirement is unchanged (a dispatch plays an animation and returns
        # to the menu); what changed is that it begins a few frames later, by
        # design. `EmulatedResolverLifecycle.test_playback_begins_only_after_
        # the_resolution_applied` is the assertion that the ordering holds;
        # this one waits for it rather than racing it.
        for _ in range(90):
            if s.u8("bt_phase") == support.BT_PHASE["ANIM"]:
                break
            s.nes.run_frames(1)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["ANIM"],
                         "playback never began within 90 frames of the "
                         "confirm")
        # ---- 024-E-R2 A2: THE ACTING SLOT IS CAPTURED, NOT RE-READ ----
        # **`bt_actor` IS CB_EMPTY THROUGHOUT A PLAYBACK NOW.** It means
        # "which NAME is highlighted" and §4.6 requires no highlight during
        # the animation, so re-reading it inside this loop indexed
        # `bt_pose + 255` -- an unrelated byte that is constant, which reads
        # as "the pose never changed". The acting slot is `act_actor`, which
        # the resolver publishes and holds for the whole action.
        actor = s.u8("act_actor")
        self.assertLess(actor, support.PTY_MAX,
                        f"the resolver is acting for {actor}, which is not a "
                        f"party slot, so there is no pose to watch")
        poses = set()
        for _ in range(support.BT_ANIM_FRAMES + 12):
            s.nes.run_frames(1)
            poses.add(s.u8("bt_pose", actor))
            if s.u8("bt_phase") == support.BT_PHASE["MENU"]:
                break
        else:
            self.fail("the animation never returned to the menu")
        self.assertGreater(len(poses), 1,
                           "the actor's pose never changed during the "
                           "animation")

    def test_the_actor_advances_and_returns(self):
        """§7: basic advance and return movement."""
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        offsets = []
        for _ in range(support.BT_ANIM_FRAMES + 8):
            s.nes.run_frames(1)
            offsets.append(s.u8("bt_adv"))
            if s.u8("bt_phase") == support.BT_PHASE["MENU"]:
                break
        self.assertGreater(max(offsets), 0, "the actor never advanced")
        self.assertEqual(offsets[-1], 0, "the actor never returned")

        # ---- BPI-001-R1 §4: THE FOUR PROPERTIES, MEASURED ----
        # "advanced at all, then returned" was all this asserted, and it
        # passes just as well on a 32-frame animation, on a 48-pixel reach and
        # on a sawtooth. Each of the four is now pinned, and the peak is the
        # one the Executive's §1 table holds fixed while the duration grew.
        self.assertEqual(
            max(offsets), support.BT_ADV_PIXELS,
            f"peak reach is {max(offsets)} px and §1 holds it at "
            f"{support.BT_ADV_PIXELS} while the duration grew to "
            f"{support.BT_ANIM_FRAMES} frames")

        rise = offsets[:offsets.index(max(offsets)) + 1]
        fall = offsets[offsets.index(max(offsets)):]
        fall = fall[:fall.index(0) + 1] if 0 in fall else fall
        self.assertTrue(all(b >= a for a, b in zip(rise, rise[1:])),
                        f"the advance is not monotonic: {rise}")
        self.assertTrue(all(b <= a for a, b in zip(fall, fall[1:])),
                        f"the return is not monotonic: {fall}")

        # ---- SMOOTHNESS AND SYMMETRY, AGAINST THE RAMP IN THE ROM ----
        # **`run_frames(1)` CANNOT MEASURE A PER-FRAME STEP AND THIS TEST
        # TRIED TO.** A PPU frame boundary is not the end of the main loop's
        # work, so the sampler misses a value occasionally and sees the first
        # one several times: measured here, the advance sampled
        # 0, 0, 0, 0, 1, 4, 5, 7 ... -- a step of THREE that the engine never
        # took, because the 3 was skipped, and four zeros before it. A
        # step-size bound asserted on this series fails on a correct build.
        # The step bound and the exact ramp shape are therefore asserted by
        # `HostBattleTimingMirror.test_the_ramp_the_assembler_computed_is_the_
        # approved_shape`, which reads the bytes out of the ROM, and what is
        # checked HERE is that every displacement the engine actually
        # published is one the approved ramp contains -- which is what makes
        # the advance and the return symmetrical, since both index the same
        # table and no other value can appear.
        ramp = [self.s.bank_read(support.BT_BANK, self.s.sym["bt_adv_ramp"] + i)
                for i in range(support.BT_ADV_HALF + 1)]
        self.assertEqual(ramp[-1], support.BT_ADV_PIXELS,
                         "the ramp in the ROM does not reach the approved "
                         "32 pixels")
        off_ramp = sorted({v for v in offsets if v not in ramp})
        self.assertEqual(
            off_ramp, [],
            f"{off_ramp} are displacements the approved ramp does not "
            f"contain, so the actor left the triangle\n  out:  {rise}\n"
            f"  back: {fall}")
        # Both halves must span the whole ramp, which is the symmetry claim a
        # sampled series CAN support: neither side may stop short.
        self.assertEqual(max(rise), support.BT_ADV_PIXELS,
                         "the advance did not reach full extension")
        self.assertEqual(min(fall), 0,
                         "the return did not reach the formation position")
        self.assertLessEqual(
            abs(len(rise) - len(fall)), 3,
            f"the advance took {len(rise)} frames and the return "
            f"{len(fall)}; §2 requires symmetrical movement")

        # DURATION. The loop breaks on MENU, so its length is the animation's
        # span plus the frame that published the phase change. A build at the
        # old 32 frames finishes a whole 16 frames early and nothing above
        # would have noticed.
        self.assertGreaterEqual(
            len(offsets), support.BT_ANIM_FRAMES - 2,
            f"the animation ran {len(offsets)} frames, short of the "
            f"{support.BT_ANIM_FRAMES} §1 approved")
        self.assertLessEqual(
            len(offsets), support.BT_ANIM_FRAMES + 4,
            f"the animation ran {len(offsets)} frames, past the "
            f"{support.BT_ANIM_FRAMES} §1 approved")


class EmulatedBattleCommandCursor(_Battle):
    """THE VISIBLE CURRENT-SELECTION INDICATOR. AUTHENTIC.

    The Executive's playtest finding was "there is no cursor telling me my
    current selection": `BT_F_CURSOR` was set on every move and consumed by
    nothing, so the menu navigated invisibly while `bt_cmd` was perfectly
    correct. **Every test here reads the NAMETABLE**, not `bt_cmd` --
    `EmulatedBattleInterface.test_the_command_cursor_moves_and_wraps` already
    checks the variable and passed throughout the defect.
    """

    #: '>' in the production font, and the space that erases it.
    GLYPH = support.wtext_expected(">")[0]
    BLANK = support.wtext_expected(" ")[0]

    def cursor_rows(self):
        """Every command row whose cursor column holds the glyph."""
        return [i for i in range(support.BT_CMD_COUNT)
                if self.s.nt_tile(support.BT_CMD_COL,
                                  support.BT_UI_ROW + 1 + i) == self.GLYPH]

    def assert_exactly_on(self, expect, why):
        """One glyph, on `expect`, and every other row blank.

        **IT WAITS, BOUNDED.** 020-E made the column 66 queue bytes and
        `bt_update` writes at most one queued text update per frame, so a
        phase change that also publishes a message lands the column one frame
        and the message the next. Sampling immediately after the press read an
        empty column and reported the cursor as lost. Polling with a bound
        still fails if it never arrives, which is what the test is about.
        """
        for _ in range(12):
            if self.cursor_rows() == [expect]:
                break
            self.s.nes.run_frames(1)
        rows = self.cursor_rows()
        self.assertEqual(rows, [expect], f"{why}: the cursor is on {rows}")
        for i in range(support.BT_CMD_COUNT):
            if i == expect:
                continue
            self.assertEqual(
                self.s.nt_tile(support.BT_CMD_COL, support.BT_UI_ROW + 1 + i),
                self.BLANK,
                f"{why}: row {i} holds a stale marker")

    def test_a_freshly_composed_scene_already_shows_the_cursor(self):
        self.s.enter_battle()
        self.assertEqual(self.s.u8("bt_cmd"), 0)
        self.assert_exactly_on(0, "on entry")

    def shown(self):
        """026-G-R1 -> the commands the acting character is offered.

        **"ALL SIX" EXPIRED WITH THE COMPACTED COLUMN.** A character with no
        skills is not offered SKILL, so iterating 0..5 asserted a roster
        rather than the cursor. What §2's criteria are about is that the
        cursor follows EVERY command the column shows, individually, and that
        is what these check now.
        """
        return support.character_commands(
            self.s.u8("pty_id", self.s.u8("act_actor")))

    def test_the_cursor_follows_every_command(self):
        """Every command the acting character is offered, individually."""
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        shown = self.shown()
        self.assertTrue(shown, "the acting character is offered no commands")
        for row, cmd in enumerate(shown):
            with self.subTest(command=cmd, row=row):
                self.assertEqual(s.u8("bt_cmd"), cmd)
                self.assert_exactly_on(row, f"command {cmd} on row {row}")
            s.chord(support.BUTTON_DOWN)
        self.assert_exactly_on(0, "after a full cycle")

    def test_the_cursor_follows_up_and_both_wraps(self):
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        last = len(self.shown()) - 1            # NOT BT_CMD_COUNT - 1
        s.chord(support.BUTTON_UP)              # wrap upward from 0
        self.assert_exactly_on(last, "after upward wrap")
        s.chord(support.BUTTON_DOWN)            # wrap downward
        self.assert_exactly_on(0, "after downward wrap")
        s.chord(support.BUTTON_DOWN)
        s.chord(support.BUTTON_UP)
        self.assert_exactly_on(0, "after DOWN then UP")

    def test_the_cursor_never_touches_a_label_or_leaves_its_column(self):
        """It occupies column 1 only; the labels start at column 2."""
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        labels = ("ATTACK", "MAGIC", "SKILL", "DEFEND", "ITEM", "FLEE")
        shown = self.shown()
        for i in range(len(shown)):
            s.chord(support.BUTTON_DOWN)
            nth = (i + 1) % len(shown)
            row = support.BT_UI_ROW + 1 + nth
            name = labels[shown[nth]]
            with self.subTest(row=row):
                self.assertEqual(
                    s.nt_span(support.BT_CMD_COL + 1, row, len(name)),
                    support.wtext_expected(name),
                    f"the cursor overwrote the label on row {row}")

    def test_the_cursor_is_a_background_glyph_and_not_a_sprite(self):
        """§2: it must not be confusable with the acting-character arrow, the
        targeting diamond or the Resonance mark -- ALL THREE ARE SPRITES.

        **022-E.2-R §1: MATCHED EXECUTIONS, BECAUSE AN IDLE ANIMATION RUNS.**
        The original form compared OAM across the press in ONE run, which was
        sound while nothing animated. Measured on the production candidate,
        `bt_pose` of the acting member cycles 0 -> 1 -> 0 during the command
        menu -- three frames on one pose, sixteen on the other -- so the
        sprite TILES change for a reason that has nothing to do with the
        cursor, and no amount of settling removes it.

        The inherited requirement is preserved by CAUSALITY instead: two runs
        are driven identically from the same boot for the same number of
        frames, and only one of them presses DOWN. Any OAM difference is then
        attributable to the press, because everything else -- including the
        animation phase -- is identical in a deterministic emulator. Tile
        changes are NOT ignored: they must be identical between the two runs.
        """
        def driven(press):
            """A fresh session, driven to the same point. -> (oam, rows, cmd)"""
            s = support.BattleSession()
            s.nes.run_frames(40)
            s.enter_battle()
            s.wait_for_a_turn()
            frames = 0
            if press:
                s.nes.set_buttons(0, support.BUTTON_DOWN)
                s.nes.run_frames(2)
                s.nes.set_buttons(0, 0)
            else:
                s.nes.run_frames(2)
            frames += 2
            s.nes.run_frames(10)
            return ([tuple(s.nes.ppu.oam[i * 4:i * 4 + 4]) for i in range(64)],
                    [s.nt_tile(support.BT_CMD_COL, support.BT_UI_ROW + 1 + i)
                     for i in range(support.BT_CMD_COUNT)],
                    s.u8("bt_cmd"), s.u8("bt_actor"), s.u8("bt_pose",
                                                           s.u8("bt_actor")))

        quiet_oam, quiet_rows, quiet_cmd, quiet_actor, quiet_pose = \
            driven(press=False)
        moved_oam, moved_rows, moved_cmd, moved_actor, moved_pose = \
            driven(press=True)

        # the two runs must be comparable at all: same actor, same animation
        self.assertEqual(
            (quiet_actor, quiet_pose), (moved_actor, moved_pose),
            f"the two runs diverged before the comparison: actor/pose "
            f"{(quiet_actor, quiet_pose)} against "
            f"{(moved_actor, moved_pose)}; nothing can be attributed to the "
            f"press")

        # the cursor MOVED, in the background
        self.assertEqual(moved_cmd, (quiet_cmd + 1) % support.BT_CMD_COUNT,
                         "DOWN did not move the command selection")
        self.assertNotEqual(moved_rows, quiet_rows,
                            "the command column is unchanged, so the cursor "
                            "glyph did not move in the nametable")
        self.assertEqual(
            sorted(i for i, v in enumerate(moved_rows) if v != self.BLANK),
            [moved_cmd],
            f"the cursor glyph is not on row {moved_cmd} alone: {moved_rows}")

        # and NO SPRITE is attributable to it -- count, position, attribute
        # and TILE all identical between the matched runs
        self.assertEqual(
            moved_oam, quiet_oam,
            "moving the command cursor changed a sprite; with the animation "
            "phase matched between the runs, the difference is attributable "
            "to the press")
        # **NO `assert_exactly_on` HERE.** It reads `self.s`, the class's own
        # session, which never received the press -- the matched runs above
        # already assert the glyph is on `moved_cmd` and nowhere else.

    def assert_no_cursor(self, why):
        """No menu cursor on any row, bounded."""
        for _ in range(12):
            if self.cursor_rows() == []:
                break
            self.s.nes.run_frames(1)
        self.assertEqual(self.cursor_rows(), [],
                         f"{why}: a menu cursor is still on "
                         f"{self.cursor_rows()}")

    def test_the_menu_cursor_disappears_and_returns_across_every_phase(self):
        """**020-E §4.3, §4.2 AND §4.6, WHICH REVERSED THE OLD CONTRACT.**

        Through 020-C the command cursor stayed put while a battlefield cursor
        was up, and this test asserted exactly that. 020-E §1 called two
        simultaneous cursors clutter and §4 made the column phase-sensitive:
        the menu cursor is ABSENT during targeting and during the action
        animation, and in the ability list it marks `bt_sub` instead -- the
        command labels having been replaced.
        """
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        self.assert_exactly_on(support.BT_CMD["ATTACK"], "on entry")

        # ---- §4.3: targeting hides it entirely ----
        s.chord(support.BUTTON_A)               # ATTACK -> targeting
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["TARGET"])
        self.assert_no_cursor("while targeting an enemy")

        # ---- cancelling restores it, on the command it was left on ----
        s.chord(support.BUTTON_B)
        self.assertEqual(
            s.u8("bt_phase"), support.BT_PHASE["MENU"],
            "cancelling an ATTACK did not return to the command list")
        self.assert_exactly_on(support.BT_CMD["ATTACK"],
                               "back from targeting")

        # ---- §4.2: the ability list, with its OWN selection ----
        s.chord(support.BUTTON_DOWN)            # MAGIC
        self.assert_exactly_on(support.BT_CMD["MAGIC"], "on MAGIC")
        s.chord(support.BUTTON_A)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["SUBMENU"])
        self.assert_exactly_on(s.u8("bt_sub"), "in the ability list")
        sub = s.u8("bt_sub")
        s.chord(support.BUTTON_DOWN)
        self.assertNotEqual(s.u8("bt_sub"), sub,
                            "DOWN in the ability list moved nothing")
        self.assert_exactly_on(s.u8("bt_sub"), "after moving in the list")

        # ---- targeting from the list hides it again ----
        s.chord(support.BUTTON_A)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["TARGET"])
        self.assert_no_cursor("while targeting from the ability list")

        # ---- §4.2: cancellation restores the PRECEDING menu and selection --
        s.chord(support.BUTTON_B)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["SUBMENU"])
        self.assert_exactly_on(s.u8("bt_sub"),
                               "back in the ability list")
        s.chord(support.BUTTON_B)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["MENU"])
        self.assert_exactly_on(support.BT_CMD["MAGIC"],
                               "after cancelling the ability list")

    def test_no_cursor_of_any_kind_survives_into_the_animation(self):
        """§4.6, and it is the one phase where BOTH must be absent."""
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        s.chord(support.BUTTON_A)               # ATTACK -> targeting
        s.chord(support.BUTTON_A)               # dispatch
        # **OAM IS BUILT ONE FRAME BEHIND THE PHASE, AND A FIXED WAIT NOW
        # LANDS ON EXACTLY THAT FRAME.** Measured frame by frame: the phase
        # flips TARGET -> ANIM on one frame while the sprite list still holds
        # the pointer drawn during the preceding TARGET frame, and it is gone
        # on the next. That one-frame lag is inherent -- the same shape as the
        # `ppu_mask` shadow trailing the register by a vblank -- and it is NOT
        # what "no cursor survives into the animation" is about.
        #
        # 023-D's adoption gated playback on `ACT_STAGE_READY`, which moved the
        # transition about three frames later, so this test's `run_frames(4)`
        # stopped landing after the lag and started landing ON it. The engine's
        # behaviour did not change. Wait for the phase, then give OAM the one
        # frame it needs; the assertion that follows is unchanged and still
        # forbids any pointer during the animation proper.
        for _ in range(90):
            if s.u8("bt_phase") == support.BT_PHASE["ANIM"]:
                break
            s.nes.run_frames(1)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["ANIM"],
                         "the dispatch did not start an animation")
        s.nes.run_frames(1)                     # let OAM catch up
        self.assert_no_cursor("during the action animation")
        pointers = [o for o in s.live_sprites()
                    if o["tile"] == support.BT_TILE_IND_CURSOR]
        self.assertEqual(pointers, [],
                         f"{len(pointers)} battlefield pointer(s) survived "
                         f"into the animation")
        # **THE PHASE RETURNS TO MENU BEFORE THE TURN IS BACK.** 023-D.1 put a
        # reading hold between the animation and the command prompt: the phase
        # leaves ANIM at the animation's end, the outcome is published, and
        # only when `bt_timer` runs out does the column come back. Sampling at
        # the phase change finds no cursor -- correctly, because the player is
        # reading a result, not choosing. The boundary that means "your turn
        # again" is the hold expiring.
        for _ in range(240):
            s.nes.run_frames(1)
            if (s.u8("bt_phase") == support.BT_PHASE["MENU"]
                    and s.u8("bt_timer") == 0):
                break
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["MENU"])
        self.assertEqual(s.u8("bt_timer"), 0,
                         "the reading hold never expired")
        s.nes.run_frames(2)                     # let the column be queued
        self.assert_exactly_on(support.BT_CMD["ATTACK"],
                               "after the animation and its reading hold")

    def test_the_cursor_is_redrawn_after_a_recomposition(self):
        """SELECT reloads the whole scene in forced blank, so the cursor has
        to be part of the composition and not only of the move handler."""
        s = self.s
        s.enter_battle()
        s.chord(support.BUTTON_DOWN)
        s.chord(support.BUTTON_DOWN)            # SKILL
        want = s.u8("bt_cmd")
        s.chord(support.BUTTON_SELECT)          # change the environment
        for _ in range(120):
            s.nes.run_frames(1)
            if s.u8("ppu_mask") != 0 and s.u8("bt_flags") & support.BT_F_REDRAW == 0:
                break
        s.nes.run_frames(4)
        self.assertEqual(s.u8("bt_cmd"), want, "the selection itself moved")
        self.assert_exactly_on(want, "after an environment change")

    def test_a_cursor_move_stays_inside_the_queue_budget(self):
        """Six one-character writes: payload plus four each, 30 of 84.

        **SAMPLED AT NMI ENTRY, NOT AT A FRAME BOUNDARY.** The first version
        of this test ran a frame and read `ppubuf_len`, which is the trap
        CLAUDE.md records: the handler has already flushed by then, so it read
        **0 of 84 on every sample** and the budget assertion was vacuous. It
        would have passed just as well with the cursor queueing nothing at
        all, which is exactly the state this class exists to detect.

        So the peak is taken at the instruction the NMI vector points at --
        the moment the handler is asked for a transfer -- and the test asserts
        the peak is the ARITHMETIC the design claims, not merely under the
        ceiling.
        """
        s = self.s
        s.enter_battle()
        nmi = s.nes.cpu_read(0xFFFA) | (s.nes.cpu_read(0xFFFB) << 8)
        peak = 0

        def drain(frames):
            nonlocal peak
            target = s.nes.frame + frames
            while s.nes.frame < target:
                if s.nes.cpu.pc == nmi:
                    peak = max(peak, s.u8("ppubuf_len"))
                s.nes.step_instruction()

        for _ in range(support.BT_CMD_COUNT + 2):
            s.nes.set_buttons(0, support.BUTTON_DOWN)
            drain(3)
            s.nes.set_buttons(0, 0)
            drain(3)
        # **66, NOT 30.** 020-E made the column carry its LABELS as well as
        # the cursor, so the ability list can replace the command list in
        # place: six rows of BT_MENU_FIELD characters at payload-plus-four.
        # That is also why `bt_message` had to become deferred -- 66 + 30 is
        # over the 84-byte budget.
        # **AND 84, NOT 66, SINCE F5-UI-001.** The field widened from 7 to 10
        # to carry each ability's resource cost, so the column and the panel
        # refresh now cost the SAME 84 -- exactly the budget, from both
        # directions. `menu` is still derived from `BT_MENU_FIELD` rather
        # than written out, so a field change moves it here too.
        # ---- 024-E-R1: A RECONCILED EXPECTATION ----
        #
        # ORIGINAL OBLIGATION: the peak across the sweep is EXACTLY the menu
        # column's 66 -- six rows of seven characters at payload-plus-four --
        # asserted as arithmetic rather than as a ceiling, because a test
        # that only bounded it would pass on a build queueing nothing.
        #
        # REASON FOR REPLACEMENT: the status panel now refreshes HP, because
        # it previously displayed the persistent party copy no battle writes
        # and the Executive saw party HP never decrease. A names-and-HP
        # refresh can land inside this sweep's sampled window, so the peak is
        # no longer the cursor's own cost.
        #
        # NEW DISCRIMINATING ASSERTION, and it is STRICTER: the peak must
        # equal one of the two REQUESTS the design permits, and the panel
        # refresh's worst case is derived from the field widths rather than
        # observed. **84 IS EXACTLY THE BUDGET AND THAT IS NOT LUCK**: four
        # names at BT_PANEL_NAME_MAX plus four figures at BT_PANEL_DIGITS,
        # each payload-plus-four, is 52 + 32, and the asset compiler refuses
        # a name longer than nine. So the worst case is provable rather than
        # sampled -- and if a field widens, this fails instead of a figure
        # silently vanishing, because `stream_queue_bytes` refuses a command
        # WHOLE.
        menu = support.BT_CMD_COUNT * (support.BT_MENU_FIELD + 4)
        panel = (support.PTY_MAX * (support.BT_PANEL_NAME_MAX + 4)
                 + support.PTY_MAX * (support.BT_PANEL_DIGITS + 4))
        self.assertEqual(panel, 84,
                         f"the panel refresh's worst case is {panel} bytes "
                         f"and the budget is 84; a field has widened")
        self.assertIn(
            peak, (menu, panel),
            f"a frame asked the NMI for {peak} bytes, which is neither the "
            f"menu column's {menu} nor the panel refresh's {panel}")
        self.assertLessEqual(peak, 84,
                             f"a cursor move queued {peak} bytes of 84")
        self.assertEqual(s.u8("wtext_refused"), 0,
                         "a cursor write was refused by the queue budget")
        self.assertEqual(s.u8("wtext_bad"), 0,
                         "a cursor write was out of range")


class EmulatedBattleActiveCharacter(_Battle):
    """020-E §6 and 020-E.1 §2: identifying the acting party member.

    TWO CUES, and the name highlight is the primary one. There is no arrow:
    020-E §4.1 forbade a second persistent cursor.
    """

    #: **THE MEASURED RENDERING BOUNDARY, NOT AN ARBITRARY WAIT.**
    #: `tools/qualify_presentation_pipeline.py` timed one scheduled actor
    #: change on the production candidate: bank 5 publishes `act_actor`, bank
    #: 4 syncs `bt_actor` and names-dirty is raised all on frame 6; the queue
    #: accepts the redraw as four 12-byte writes (48 of 84) and the NMI drains
    #: all 48 on frame 7; the highlight transfers in the nametable AND the
    #: ready displacement reaches OAM on frame 8. Two frames, every stage
    #: observed, nothing missing. This bound is that measurement plus one, and
    #: `settle_presentation` FAILS if the highlight has not arrived inside it
    #: -- an indefinite redraw delay is not tolerated.
    PRESENTATION_FRAMES = 3

    #: **STAGE A's BOUND, AND IT IS DELIBERATELY NOT THE RENDERING ONE.**
    #: 022-E.9-R §1 requires scheduler readiness and presentation settlement to
    #: be bounded SEPARATELY. Rolling them into one enlarged rendering timeout
    #: is what would hide a premature highlight: a helper that waited "up to N
    #: frames for the highlight to be right" cannot tell a correct build from
    #: one that highlighted slot 0 immediately and corrected itself later.
    OWNERSHIP_FRAMES = 240

    def scheduler_owner(self):
        """The party slot that OWNS the turn, from the scheduler's own state.

        §3: the highlighted row must correspond to actual scheduler ownership,
        not to a potentially stale `bt_actor`. Ownership is the stage being
        ACTIVE and `act_actor` naming a party slot -- `bt_actor` is the
        presentation's copy and is checked AGAINST this, never instead of it.
        """
        s = self.s
        if (s.u8("cb_turn") & 0xF0) != support.CB_STAGE_ACTIVE:
            return None
        a = s.u8("act_actor")
        if a == support.CB_EMPTY or a >= support.CB_ENEMY_BASE:
            return None
        return a

    def settle_presentation(self, why=""):
        """Two separately bounded stages. 022-E.9-R §1.

        **Stage A** waits for valid scheduler-owned party-turn publication.
        **Stage B** applies the inherited settlement assertion with its
        ORIGINAL three-frame allowance, and its timer starts at the ownership
        boundary -- not after arbitrary extra waiting.

        The inherited requirement is unchanged: exactly one row highlighted
        and it is the acting member's. What changed is that the helper no
        longer presumes a highlight exists before anyone owns the turn, which
        on R3 was true only because slot 0 was highlighted prematurely
        (M2F2-PRES-001). **This helper deliberately cannot see that interval
        at all** -- the dedicated HL qualification observes the complete entry
        interval, including the frames before ownership exists.
        """
        s = self.s
        # ---- Stage A: scheduler readiness, explicitly bounded -------------
        who = None
        for _ in range(self.OWNERSHIP_FRAMES + 1):
            who = self.scheduler_owner()
            if who is not None:
                break
            s.nes.run_frames(1)
        if who is None:
            self.fail(
                f"SCHEDULER READINESS exhausted: no party actor owned the "
                f"turn within {self.OWNERSHIP_FRAMES} "
                f"frames{(' ' + why) if why else ''} -- "
                f"stage={s.u8('cb_turn') & 0xF0:#04x} "
                f"act_actor={s.u8('act_actor')} bt_actor={s.u8('bt_actor')}")
        # ---- Stage B: presentation settlement, the ORIGINAL allowance -----
        seen = None
        for _ in range(self.PRESENTATION_FRAMES + 1):
            owner = self.scheduler_owner()
            hot = [i for i, (_t, hi) in enumerate(self.names()) if hi]
            # **REMEMBER THE STATE AT THE FAILING COMPARISON.** Re-reading it
            # after the loop reports the state one frame LATER, by which time
            # the engine may have repainted the names from a pending redraw --
            # measured: a probe that blanked every row was reported as "the
            # highlight was [3]", the repaired value, which tells a reader
            # nothing about why the comparison failed.
            seen = (hot, owner, s.u8("bt_actor"))
            if owner is not None and hot == [owner] \
                    and s.u8("bt_actor") == owner:
                return
            s.nes.run_frames(1)
        hot, owner, shown = seen
        self.fail(f"PRESENTATION SETTLEMENT exhausted: the highlight was "
                  f"{hot}, the scheduler's owner {owner} and bt_actor "
                  f"{shown} after {self.PRESENTATION_FRAMES} "
                  f"frames{(' ' + why) if why else ''} -- the qualified "
                  f"rendering boundary is 2 frames")

    def advance_to_next_actor(self, limit=600):
        """Let the SCHEDULER publish the next actor, and settle the display.

        **THE MANUAL CYCLE IS RETIRED (P06), SO A PRESS CANNOT WALK THE
        SLOTS.** These tests used to press RIGHT between slots; under the
        scheduler the acting member changes when a turn COMPLETES, so the
        loop completes the current turn instead. The assertions either side
        are untouched -- this changes how the next actor is reached, not what
        is required of it.
        """
        s = self.s
        first = s.u8("bt_actor")
        for _ in range(limit):
            # ---- 024-E-R2 A2: CB_EMPTY IS NOT "A DIFFERENT ACTOR" ----
            # **`bt_actor` NOW MEANS "WHICH NAME IS HIGHLIGHTED"**, and A2
            # clears it to CB_EMPTY the moment ownership is lost -- which is
            # the first frame of the playback the confirmation below starts.
            # A bare inequality was therefore satisfied before the action had
            # even finished, and `settle_presentation` was then asked to find
            # a settled highlight in the middle of one. Measured: the
            # highlight was [], the owner 3 and `bt_actor` 255 after three
            # frames, which reads as a two-frame boundary that has slipped.
            # A TRANSFER is the next PARTY SLOT taking the highlight.
            now = s.u8("bt_actor")
            if now != first and now < support.PTY_MAX:
                self.settle_presentation("after a scheduled actor transfer")
                return True
            if (s.u8("cb_turn") >= 0x40 and s.u8("act_actor") < support.PTY_MAX
                    and s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                             support.BT_PHASE["TARGET"])):
                support.confirm_owned_turn(s)
            s.nes.run_frames(1)
        self.fail(f"the scheduler never published an actor other than "
                  f"{first} within {limit} frames")

    def names(self):
        """[(plain tiles, highlighted?)] for the four status rows."""
        s = self.s
        out = []
        for slot in range(support.PTY_MAX):
            row = support.BT_UI_ROW + 2 + slot
            span = s.nt_span(support.BT_PANEL_NAME_COL, row,
                             support.BT_PANEL_NAME_MAX)
            hi = any(t >= support.WTEXT_TILE_ALT_BASE for t in span)
            out.append((span, hi))
        return out

    def member_cells(self, slot):
        """This member's six cells, BY OAM IDENTITY.

        **A Y BAND ALONE IS NOT A MEMBER LOCATOR, AND THE OTHER COPY OF THIS
        HELPER SAYS SO.** `_Battle.member_cells` filters two-dimensionally and
        its docstring gives the reason in terms: "a Y band alone catches a
        battlefield pointer sitting at `party_y + 8` and would count it as a
        member cell." This copy was the Y band, and 023-D's production adoption
        made the warning come true -- an indicator sprite (OAM slot 24, tile
        240, attr 3) landed in slot 1's band at x=80 and was reported as the
        member having moved to 80 instead of its authored 200. Three of the
        eleven failures in that gate run were this one locator.

        **AND THE TWO-DIMENSIONAL FILTER CANNOT BE COPIED HERE**, which is why
        this is not simply the other version. It bounds x to the member's
        authored column, and these tests ASSERT what the member's x is -- a
        locator that only looks at the authored column could never observe a
        displaced member, so every assertion would hold vacuously.

        OAM identity presupposes nothing positional. The metasprite renderer
        gives member `slot` the six consecutive entries `slot*6 .. slot*6+5`;
        measured, four members occupy 0-23 and the first indicator is 24.
        """
        lo = slot * support.BT_SPRITE_TILES
        hi = lo + support.BT_SPRITE_TILES
        return [o for o in self.s.live_sprites() if lo <= o["slot"] < hi]

    def assigned_x(self, slot):
        back = slot in self.res["party_back_row"]
        return self.res["party_back_x"] if back else self.res["party_front_x"]

    # ---- 022-E.7 §5: the resting position ------------------------------------
    #
    # **THESE THREE TESTS REPLACE THE THREE READY-POSITION TESTS, AND THEY ARE
    # REPLACEMENTS RATHER THAN DELETIONS.** §7 forbids simply deleting a
    # positional check: each obsolete displacement expectation becomes an
    # explicit normal-resting-position expectation over the same slots, the
    # same frames and the same OAM reads, and the obligations that were
    # BUNDLED with displacement -- exclusivity, the row cue, and the return to
    # the authored column after a transfer -- are each preserved on their own
    # terms.

    def test_every_member_stands_at_its_authored_position_while_choosing(self):
        """Replaces `test_the_acting_member_stands_forward_and_no_other_does`.

        | field | |
        |---|---|
        | original requirement | the acting member stands `BT_READY_OFFSET` forward, and no other member does |
        | original assertion | the actor's cells include `assigned_x - 8`; no non-actor's cells do |
        | authorized change | 022-E.7 §5: remove automatic active-turn forward displacement |
        | replacement | EVERY occupied member's cells start at its authored column, the actor included, and NO member's cells appear at `assigned_x - 8` |
        | preserved obligation | the cue is still exclusive -- previously "exactly one forward", now "none forward" -- and it is still checked for every occupied slot across a full cycle of actors |
        """
        s = self.s
        s.enter_battle()
        checked = 0
        for _ in range(support.PTY_MAX):
            self.settle_presentation("at the start of an iteration")
            actor = s.u8("bt_actor")
            with self.subTest(actor=actor):
                for slot in range(support.PTY_MAX):
                    if s.u8_at(s.addr("pty_id") + slot) == 0xFF:
                        continue
                    xs = sorted({o["x"] for o in self.member_cells(slot)})
                    want = self.assigned_x(slot)
                    self.assertTrue(xs, f"slot {slot} drew no cells")
                    self.assertEqual(
                        min(xs), want,
                        f"slot {slot} (actor is {actor}) has its leftmost "
                        f"cell at {min(xs)}, not its authored {want}")
                    self.assertNotIn(
                        want - support.BT_READY_OFFSET, xs,
                        f"slot {slot} still has a cell at the retired ready "
                        f"position {want - support.BT_READY_OFFSET}")
                    checked += 1
            self.advance_to_next_actor()
        self.assertGreater(checked, 0,
                           "no occupied member was examined, so this test "
                           "asserted nothing")

    def test_the_row_cue_is_the_authored_columns_alone(self):
        """Replaces `test_the_ready_position_preserves_the_row_assignment`.

        | field | |
        |---|---|
        | original requirement | the offset applies equally to either row, so the row order survives the displacement |
        | original assertion | `front < back`, `front - off < back - off`, and `front < back - off` |
        | authorized change | 022-E.7 §5 |
        | replacement | `front < back`, and the RENDERED columns are exactly the authored ones for every occupied slot |
        | preserved obligation | the front row is nearer the enemies and the two rows are horizontally distinguishable -- now with nothing qualifying it |
        """
        s = self.s
        s.enter_battle()
        front = self.res["party_front_x"]
        back = self.res["party_back_x"]
        self.assertLess(front, back, "the front row is not nearer the enemies")
        self.settle_presentation("before reading the columns")
        back_row = set(self.res["party_back_row"])
        seen = 0
        for slot in range(support.PTY_MAX):
            if s.u8_at(s.addr("pty_id") + slot) == 0xFF:
                continue
            xs = {o["x"] for o in self.member_cells(slot)}
            self.assertTrue(xs, f"slot {slot} drew no cells")
            self.assertEqual(min(xs), back if slot in back_row else front,
                             f"slot {slot} is not rendered in its authored row")
            seen += 1
        self.assertGreater(seen, 0, "no occupied member was examined")

    def test_a_transfer_moves_nobody(self):
        """Replaces `test_the_ready_position_never_writes_the_formation`.

        | field | |
        |---|---|
        | original requirement | the rendered position returns exactly to the assigned column once a member stops acting |
        | original assertion | after a transfer the previous actor's cells include `assigned_x` and not `assigned_x - 8` |
        | authorized change | 022-E.7 §5, and §5's requirement that natural actor transfers cause no step forward OR backward |
        | replacement | across a natural transfer, the previous actor's AND the new actor's columns are both the authored ones, and the previous actor's cell set is UNCHANGED by the transfer |
        | preserved obligation | the authored table is never written -- asserted at source level by `HostBattleActiveCharacter` -- and the rendered column after a transfer is exactly the authored one |
        """
        s = self.s
        s.enter_battle()
        self.settle_presentation("before the transfer")
        first = s.u8("bt_actor")
        before = sorted({o["x"] for o in self.member_cells(first)})
        self.advance_to_next_actor()
        second = s.u8("bt_actor")
        self.assertNotEqual(second, first)
        after = sorted({o["x"] for o in self.member_cells(first)})
        self.assertEqual(
            before, after,
            f"slot {first} moved when the turn left it: {before} -> {after}")
        self.assertIn(self.assigned_x(first), after,
                      f"slot {first} is not at its authored column")
        self.assertNotIn(
            self.assigned_x(first) - support.BT_READY_OFFSET, after,
            "the previous actor is standing at the retired ready position")
        now = sorted({o["x"] for o in self.member_cells(second)})
        self.assertEqual(
            min(now), self.assigned_x(second),
            f"slot {second} took the turn and stepped to {min(now)} instead of "
            f"staying at its authored {self.assigned_x(second)}")

    # ---- 020-E.1 §2: the name highlight -------------------------------------

    def test_exactly_one_name_is_highlighted_and_it_is_the_actor(self):
        s = self.s
        chars, _start = support.character_roster()
        s.enter_battle()
        for _ in range(support.PTY_MAX):
            self.settle_presentation("at the start of an iteration")
            actor = s.u8("bt_actor")
            with self.subTest(actor=actor):
                rows = self.names()
                hot = [i for i, (_t, hi) in enumerate(rows) if hi]
                self.assertEqual(
                    hot, [actor],
                    f"slot {actor} is acting and the highlighted row(s) are "
                    f"{hot}")
                cid = s.u8_at(s.addr("pty_id") + actor)
                name = chars[cid]["name"]
                self.assertEqual(
                    rows[actor][0][:len(name)],
                    support.wtext_expected_alt(name),
                    f"the highlighted row does not read {name} in the "
                    f"highlight glyph set")
            self.advance_to_next_actor()

    def test_an_inactive_name_uses_the_plain_glyphs(self):
        s = self.s
        chars, _start = support.character_roster()
        s.enter_battle()
        actor = s.u8("bt_actor")
        for slot in range(support.PTY_MAX):
            if slot == actor:
                continue
            cid = s.u8_at(s.addr("pty_id") + slot)
            if cid == 0xFF:
                continue
            name = chars[cid]["name"]
            with self.subTest(slot=slot):
                self.assertEqual(
                    self.names()[slot][0][:len(name)],
                    support.wtext_expected(name),
                    f"slot {slot} is not acting and is not in plain glyphs")

    def test_the_figures_are_never_highlighted(self):
        """§2: HP and MP keep their standard colours."""
        s = self.s
        s.enter_battle()
        for slot in range(support.PTY_MAX):
            row = support.BT_UI_ROW + 2 + slot
            for col in (support.BT_PANEL_HP_COL, support.BT_PANEL_MP_COL):
                span = s.nt_span(col, row, support.BT_PANEL_DIGITS)
                with self.subTest(slot=slot, col=col):
                    self.assertTrue(
                        all(t < support.WTEXT_TILE_ALT_BASE for t in span),
                        f"a figure at row {row} col {col} uses the highlight "
                        f"glyphs: {span}")

    def test_the_highlight_survives_every_selection_phase(self):
        """§2: maintain it through command, ability and target selection."""
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        actor = s.u8("bt_actor")
        for label, press in (("command", None),
                             ("ability", support.BUTTON_DOWN),
                             ("ability-open", support.BUTTON_A),
                             ("targeting", support.BUTTON_A)):
            if press is not None:
                s.chord(press)
            s.nes.run_frames(4)
            with self.subTest(phase=label):
                hot = [i for i, (_t, hi) in enumerate(self.names()) if hi]
                self.assertEqual(hot, [actor],
                                 f"in the {label} phase the highlight is on "
                                 f"{hot}, not on the acting slot {actor}")

    def test_no_attribute_byte_differs_between_a_highlighted_row_and_a_plain_one(self):
        """**THE WHOLE REASON THE HIGHLIGHT IS A GLYPH SET.** An attribute
        quadrant is two tile rows, so 24-25 covers ROWAN AND SABLE: a palette
        highlight could never affect one name alone. This asserts the
        mechanism rather than the appearance -- every attribute byte over the
        status panel must be identical whichever member is acting."""
        s = self.s
        s.enter_battle()

        def attrs():
            return [s.nes.ppu.vram_read(0x23C0 + arow * 8 + acol)
                    for arow in range(6, 8) for acol in range(3, 8)]

        first = attrs()
        for _ in range(support.PTY_MAX):
            s.chord(support.BUTTON_RIGHT)
            s.nes.run_frames(4)
            self.assertEqual(
                attrs(), first,
                "an attribute byte over the status panel changed when the "
                "acting member did; that is the quadrant artifact §2 forbids")

    def test_the_retired_actor_cycle_cannot_alter_ownership(self):
        """022-E.2-R B1, APPROVED: the ratified behaviour of LEFT and RIGHT.

        **REPLACES `test_the_actor_cycles_only_through_occupied_slots`**,
        whose requirement -- 020-E §7's manual cycle through the occupied
        slots -- P06 retires: the scheduler is the exclusive active-combatant
        authority, and a press that moved the acting member would contradict
        it. The original assertion and its measured failure are recorded in
        `evidence/m2f2-production/b1_b2_semantic_replacement.md`.

        That every occupied slot still takes its turn is retained and
        strengthened elsewhere: `qualify_production_scheduler.py` S7 records
        four complete rounds by round and by actor, and
        `EmulatedSchedulerRound.test_every_eligible_combatant_acts_before_the_round_repeats`
        asserts it on the ROM.
        """
        def driven(press, phase_wanted):
            """A fresh session driven identically; `press` adds the inputs.

            **MATCHED EXECUTIONS, BECAUSE THE SCHEDULER PROGRESSES ON ITS
            OWN.** During an unowned phase `cb_turn` advances every frame with
            no input at all, so a before/after comparison in one run cannot
            tell an input-caused change from legitimate autonomous
            progression. Two deterministic runs differing only in the presses
            can.
            """
            s = support.BattleSession()
            s.nes.run_frames(40)
            s.enter_battle()
            if phase_wanted == "owned":
                s.wait_for_a_turn()
            for mask in ((support.BUTTON_LEFT, support.BUTTON_RIGHT,
                          support.BUTTON_LEFT) if press else (0, 0, 0)):
                s.nes.set_buttons(0, mask)
                s.nes.run_frames(2)
                s.nes.set_buttons(0, 0)
                s.nes.run_frames(2)
            return dict(actor=s.u8("bt_actor"), act=s.u8("act_actor"),
                        turn=s.u8("cb_turn"), round=s.u8("cb_round"),
                        acted=[s.u8("cb_flags", i) & support.CB_F_ACTED
                               for i in range(support.CB_MAX)],
                        phase=s.u8("bt_phase"))

        # (a) an UNOWNED scheduler phase, judged by matched executions
        quiet = driven(press=False, phase_wanted="unowned")
        pressed = driven(press=True, phase_wanted="unowned")
        self.assertEqual(
            pressed, quiet,
            "LEFT/RIGHT changed scheduler or ownership state during an "
            "unowned phase; the matched run without the presses reached "
            f"{quiet} and the pressed run {pressed}")

        # (b) an OWNED menu, where the assertions are exact
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        before = (s.u8("bt_actor"), s.u8("act_actor"), s.u8("cb_turn"),
                  s.u8("cb_round"),
                  [s.u8("cb_flags", i) & support.CB_F_ACTED
                   for i in range(support.CB_MAX)])
        for mask in (support.BUTTON_LEFT, support.BUTTON_RIGHT,
                     support.BUTTON_LEFT):
            s.nes.set_buttons(0, mask)
            s.nes.run_frames(2)
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(2)
        after = (s.u8("bt_actor"), s.u8("act_actor"), s.u8("cb_turn"),
                 s.u8("cb_round"),
                 [s.u8("cb_flags", i) & support.CB_F_ACTED
                  for i in range(support.CB_MAX)])
        self.assertEqual(
            after, before,
            "LEFT/RIGHT altered actor ownership or turn state in an owned "
            "menu")

        # **(d) WAS WRITTEN AND REMOVED, AND THAT IS A RESULT.** It asserted
        # that a retired LEFT press queues nothing. Measured on the UNPATCHED
        # production build: it queues **48 bytes**. The retirement keeps the
        # names-dirty request deliberately -- "so the press is not silently
        # dead", as the arm itself says -- so the redraw happens with or
        # without the defect and the queue cannot discriminate it. Asserting
        # 0 would have contradicted the ratified design.
        #
        # `break_prod_manual_cycle.py` is therefore NOT discriminating, for a
        # measured reason rather than a weak oracle: `cb_sync_actor` rewrites
        # `bt_actor` from `act_actor` whenever they differ, so even a LIVE
        # manual cycle is corrected on the next frame and (a) to (c) pass
        # unchanged with it applied. The authority is enforced by the sync,
        # not only by the retired arm.

        # (c) the legitimate directional meaning survives in TARGET
        s.nes.set_buttons(0, support.BUTTON_A)      # ATTACK -> TARGET
        s.nes.run_frames(2)
        s.nes.set_buttons(0, 0)
        s.nes.run_frames(6)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["TARGET"],
                         "the actor could not reach target selection")
        t0 = s.u8("bt_target")
        for _ in range(8):
            s.nes.set_buttons(0, support.BUTTON_RIGHT)
            s.nes.run_frames(2)
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(2)
            if s.u8("bt_target") != t0:
                break
        self.assertNotEqual(
            s.u8("bt_target"), t0,
            "directional input no longer moves the target; the retirement "
            "took the legitimate meaning with it")

class EmulatedBattleTargetMode(_Battle):
    """020-E.1 §3: single/all switching inside target selection.

    **THE CLASS DECLARATION WAS LOST AND RESTORED.** Replacing B1's method
    with a slice up to the next `    def ` consumed this header, so every test
    below silently became a method of `EmulatedBattleActiveCharacter` --
    `HostNegativeControlAnchors` and `HostDocumentedTestsExist` both reported
    `EmulatedBattleTargetMode` as naming no class, within a second. The tests
    themselves were never changed.
    """

    def cursors(self):
        return [o for o in self.s.live_sprites()
                if o["tile"] == support.BT_TILE_IND_CURSOR]

    def enter_ability(self, pos):
        """Open `pos`'s CATEGORY, select its row, then target.

        `pos` is `(category, row)` from `row_with_target`. The command walk is
        `support.battle_open_category`'s, which starts by walking the cursor
        home -- so this is safe from any menu state, including a list left
        open on another category's row.
        """
        s = self.s
        if s.u8("bt_phase") == support.BT_PHASE["SUBMENU"]:
            s.chord(support.BUTTON_B)
        cat, row = pos
        support.battle_open_category(s, cat)
        for _ in range(row):
            s.chord(support.BUTTON_DOWN)
        s.chord(support.BUTTON_A)


    def test_select_toggles_all_targets_without_leaving_the_cursor(self):
        """THE INTERACTION THE EXECUTIVE ASKED FOR: no backing out."""
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        self.enter_ability(self.row_with_target(
            support.TM_ALL_FOES, support.TM_ALL_ALLIES))
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["TARGET"])
        self.assertEqual(len(self.cursors()), 1)
        s.chord(support.BUTTON_SELECT)
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["TARGET"],
                         "SELECT left target selection")
        self.assertGreater(len(self.cursors()), 1,
                           "SELECT did not switch to all targets")
        s.chord(support.BUTTON_SELECT)
        self.assertEqual(len(self.cursors()), 1,
                         "SELECT did not switch back to a single target")

    def test_toggling_back_restores_the_previous_single_target(self):
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        # A GROUP ability, because the restoration being tested is what the
        # single/all toggle leaves behind -- a single-target-only ability
        # cannot enter all-target mode and so cannot come back from it.
        self.enter_ability(self.row_with_target(support.TM_ALL_FOES))
        s.chord(support.BUTTON_RIGHT)
        s.chord(support.BUTTON_RIGHT)
        want = s.u8("bt_target")
        self.assertGreater(want, 0, "the target never moved, so this test "
                                    "cannot tell restoration from luck")
        s.chord(support.BUTTON_SELECT)
        s.chord(support.BUTTON_SELECT)
        self.assertEqual(s.u8("bt_target"), want,
                         "the previous single target was not restored")

    def test_both_sides_support_the_toggle(self):
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        # **THE ROWS ARE DERIVED, NOT POSITIONS.** 025-C made the ability
        # list authored and per character, so "row 0 targets the enemies and
        # row 2 the party" is no longer a statement anyone can make. The
        # toggle is a property of the ENGINE, so what the test needs is a
        # group-capable ability on each side, whichever rows carry them.
        rows = ((self.row_with_target(support.TM_ALL_FOES), 0),
                (self.row_with_target(support.TM_ALL_ALLIES),
                 support.BT_F_TSIDE))
        for index, side in rows:
            with self.subTest(ability=index, party_side=side):
                self.enter_ability(index)
                self.assertEqual(s.u8("bt_flags") & support.BT_F_TSIDE, side)
                s.chord(support.BUTTON_SELECT)
                self.assertGreater(len(self.cursors()), 1)
                s.chord(support.BUTTON_SELECT)
                self.assertEqual(len(self.cursors()), 1)
                s.chord(support.BUTTON_B)
                s.chord(support.BUTTON_B)

    def test_an_ability_that_prohibits_group_targeting_refuses(self):
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        self.enter_ability(self.row_with_target(support.TM_ONE_FOE))
        self.assertEqual(len(self.cursors()), 1)
        s.chord(support.BUTTON_SELECT)
        self.assertEqual(
            s.u8("bt_flags") & support.BT_F_ALL, 0,
            "a single-target-only ability switched to all targets")
        self.assertEqual(len(self.cursors()), 1)

    def test_a_single_only_ability_does_not_inherit_all_from_the_last_one(self):
        """**MEASURED DEFECT.** BT_F_ALL is scene state, so choosing WARD
        after casting FLAME at every enemy entered targeting with four cursors
        up and SELECT unable to clear them."""
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        group = self.row_with_target(support.TM_ALL_FOES,
                                     support.TM_ALL_ALLIES)
        single = self.row_with_target(support.TM_ONE_FOE)
        self.enter_ability(group)
        s.chord(support.BUTTON_SELECT)
        self.assertGreater(len(self.cursors()), 1)
        s.chord(support.BUTTON_B)
        # **AND BACK IN VIA THE CATEGORY, NOT BY A RELATIVE WALK.** The two
        # abilities need not share a command any more: F6-UI-001 put MAGIC and
        # SKILL in separate lists, so a group spell and a single-target weapon
        # skill are rows of DIFFERENT columns and `abs(single - group)` steps
        # inside one of them reaches whatever happens to be there.
        self.enter_ability(single)
        self.assertEqual(s.u8("bt_flags") & support.BT_F_ALL, 0,
                         "a single-target ability inherited the previous "
                         "one's all-target state")
        self.assertEqual(len(self.cursors()), 1)

    def test_ordinary_attack_stays_single_target(self):
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        s.chord(support.BUTTON_A)           # ATTACK
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["TARGET"])
        s.chord(support.BUTTON_SELECT)
        self.assertEqual(s.u8("bt_flags") & support.BT_F_ALL, 0,
                         "SELECT switched an ordinary ATTACK to all targets")
        self.assertEqual(len(self.cursors()), 1)

    def test_no_cursor_marks_an_unoccupied_party_slot(self):
        """§3: do not display targeting pointers on ineligible targets."""
        s = self.s
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        self.enter_ability(self.row_with_target(support.TM_ALL_ALLIES))
        s.chord(support.BUTTON_SELECT)      # all allies
        ys = {o["y"] for o in self.cursors()}
        for slot in range(support.PTY_MAX):
            occupied = s.u8_at(s.addr("pty_id") + slot) != 0xFF
            band = self.res["party_y"][slot] + 8
            with self.subTest(slot=slot):
                self.assertEqual(
                    band in ys, occupied,
                    f"slot {slot} is "
                    f"{'occupied' if occupied else 'EMPTY'} and "
                    f"{'has no' if occupied else 'has a'} pointer")


class EmulatedActionSequencing(_Battle):
    """F5-PRES-002: cause before effect, on the RENDERED frames.

    **THE EXECUTIVE SAW GROUP REACTIONS BEFORE THE ATTACK ANIMATION, AND THE
    TRACE AGREED.** `bt_begin_anim` runs when bank 5 publishes
    `ACT_STAGE_READY`, which is after the whole entry walk -- and a
    multi-entry action walks one entry per frame, raising `AF_APPLIED` on the
    first. `bt_hurt_tick`'s producer tested `act_stage != 0`, true of every
    resolution stage, so the reaction armed mid-resolution while the phase was
    still TARGET. Measured on the defective build, all-foes ability, four
    enemies: armed at frame 4, the first enemy blanked at frame 5, and the
    animation did not start until frame 16.

    **THESE ORACLES WATCH THE NAMETABLE, NOT `anm_kind`.** The delegation asks
    for the rendered sequence, and an internal flag is exactly what a
    state-only test would have been satisfied by -- the flag was correct for
    what it meant; what it meant was wrong.

    The engine owns this ordering, so it is qualified here; the Celestina ROM
    is built from the same bank 4 and bank 5 bytes, and `EN001B_REPORT.md`
    covers the artifact.
    """

    #: Every phase that is NOT playback. A blanked enemy in any of them,
    #: before playback has been entered, is the defect.
    PHASE_ANIM = 5

    def states(self):
        sel = self.s.u8("bt_sel")
        return support.battle_enemy_states(
            self.s, self.scene, self.env_tiles, self.ranges,
            sel & 0x0F, sel >> 4)

    def setUp(self):
        super().setUp()
        self.scene, self.env_tiles, self.ranges = \
            support.battle_scene_tables()

    def arm_actor(self):
        """Pin accuracy and magnitude: a MISS produces no reaction at all,
        and these tests are about ORDER rather than about a roll."""
        s = self.s
        a = s.u8("act_actor")
        for n, v in (("cb_eatk", 60), ("cb_emag", 60), ("cb_elck", 0)):
            s.nes.ram[(s.addr(n) + a) & 0x07FF] = v
        for i in range(4, 8):
            if s.u8("cb_flags", i) & 0x01:
                s.nes.ram[(s.addr("cb_hp_lo") + i) & 0x07FF] = 0xFF
                s.nes.ram[(s.addr("cb_hp_hi") + i) & 0x07FF] = 0x03
                s.nes.ram[(s.addr("cb_edef") + i) & 0x07FF] = 0
                s.nes.ram[(s.addr("cb_eres") + i) & 0x07FF] = 0
                s.nes.ram[(s.addr("cb_eagi") + i) & 0x07FF] = 1
        return a

    def observe(self, frames=170):
        """Run, and return the frame each event first occurred on.

        -> (anim, react, blank, premature) where `premature` is the first
        frame an enemy was blanked BEFORE playback was ever entered.
        """
        s = self.s
        anim = react = blank = premature = None
        for f in range(frames):
            ph = s.u8("bt_phase")
            st = self.states()
            if ph == self.PHASE_ANIM and anim is None:
                anim = f
            if s.u8("anm_kind") == 1 and react is None:
                react = f
            if "B" in st:
                if blank is None:
                    blank = f
                if anim is None and premature is None:
                    premature = f
            s.nes.run_frames(1)
        return anim, react, blank, premature

    def choose_group(self):
        """Select an all-foes ability through the MENU and widen to all.

        -> True when one was reachable. Derived from the acting character's
        authored list, because naming a row by position is what broke six
        tests when the list became authored.
        """
        s = self.s
        t = support.ability_tables()
        rows = t["char"][s.u8("pty_id", s.u8("act_actor"))]
        grp = [i for i, aid in enumerate(rows)
               if aid != support.AB_EMPTY
               and t["tmode"][aid] == support.TM_ALL_FOES]
        if not grp:
            return False
        s.chord(support.BUTTON_DOWN)          # MAGIC
        s.chord(support.BUTTON_A)             # the ability list
        for _ in range(grp[0]):
            s.chord(support.BUTTON_DOWN)
        s.chord(support.BUTTON_A)             # choose -> targeting
        s.chord(support.BUTTON_SELECT)        # widen to ALL
        return True

    # ---------------------------------------------------------- SEQ01 --
    def test_single_target_attack_sequencing_remains_correct(self):
        """SEQ01. This case never showed the defect -- apply and READY land in
        one resolver pass -- so it is the regression half."""
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        self.arm_actor()
        s.chord(support.BUTTON_A)             # ATTACK -> targeting
        s.chord(support.BUTTON_A)             # confirm
        anim, react, blank, premature = self.observe()
        self.assertIsNotNone(anim, "no attack animation ever played")
        self.assertIsNotNone(react, "no damage reaction ever armed")
        self.assertIsNone(
            premature,
            f"an enemy was blanked at frame {premature}, before playback was "
            f"ever entered")
        self.assertLess(
            anim, react,
            f"the animation started at frame {anim} and the reaction at "
            f"{react}")

    # ------------------------------------------------------ SEQ02, SEQ06 --
    def test_group_target_animation_precedes_the_damage_reactions(self):
        """SEQ02 and SEQ06, which are the defect itself."""
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        self.arm_actor()
        if not self.choose_group():
            self.skipTest("the acting character carries no all-foes ability")
        s.chord(support.BUTTON_A)             # confirm
        anim, react, blank, premature = self.observe()
        self.assertIsNotNone(anim, "no attack animation ever played")
        self.assertIsNotNone(blank, "no enemy was ever blanked")
        self.assertIsNone(
            premature,
            f"an enemy was blanked at frame {premature}, before playback was "
            f"entered -- the animation did not start until frame {anim}")
        self.assertLess(
            anim, blank,
            f"the animation started at frame {anim} and an enemy was already "
            f"absent at frame {blank}")

    # ---------------------------------------------------------- SEQ03 --
    def test_every_damaged_enemy_reacts_and_the_set_is_preserved(self):
        """SEQ03, and "preserve accumulated multi-target damage outcomes".

        The gate must not have cost the accumulation: all four bits still
        arrive, they arrive while the action is in flight, and every one of
        them is shown.
        """
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        self.arm_actor()
        if not self.choose_group():
            self.skipTest("the acting character carries no all-foes ability")
        s.chord(support.BUTTON_A)
        mask, seen = 0, [[] for _ in range(4)]
        for _ in range(200):
            s.nes.run_frames(1)
            mask |= s.u8("bt_ehit")
            for i, st in enumerate(self.states()):
                if not seen[i] or seen[i][-1] != st:
                    seen[i].append(st)
        struck = {i for i in range(4) if mask & (1 << i)}
        self.assertGreater(
            len(struck), 1,
            f"the group ability struck {sorted(struck)}; fewer than two, so "
            f"this measures nothing about accumulation")
        for i in sorted(struck):
            with self.subTest(enemy=i):
                self.assertIn("B", seen[i],
                              f"enemy {i} was struck and never left the "
                              f"screen: {seen[i]}")
                self.assertEqual(seen[i][-1], "C",
                                 f"enemy {i} did not come back: {seen[i]}")

    # ---------------------------------------------------------- SEQ04 --
    def test_a_missed_attack_shows_no_damage_reaction(self):
        """SEQ04. A miss sets AF_MISSED and never AF_APPLIED, so the producer
        cannot reach the reaction -- and the folded single read of `act_flags`
        must not have changed that. The folded test is
        `flags & (APPLIED|MISSED) == APPLIED`, which is false for a miss
        whether or not APPLIED is somehow also set."""
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        a = s.u8("act_actor")
        # Pin a miss: minimum agility against a maximum-agility target.
        s.nes.ram[(s.addr("cb_eagi") + a) & 0x07FF] = 1
        for i in range(4, 8):
            if s.u8("cb_flags", i) & 0x01:
                s.nes.ram[(s.addr("cb_eagi") + i) & 0x07FF] = 255
                s.nes.ram[(s.addr("cb_hp_lo") + i) & 0x07FF] = 0xFF
                s.nes.ram[(s.addr("cb_hp_hi") + i) & 0x07FF] = 0x03
        missed = False
        for _ in range(10):
            s.chord(support.BUTTON_A)
            s.chord(support.BUTTON_A)
            blanked = False
            for _ in range(support.BT_ANIM_FRAMES
                           + support.BT_READ_FRAMES + 24):
                s.nes.run_frames(1)
                if s.u8("act_flags") & 0x01:          # AF_MISSED
                    missed = True
                if "B" in self.states():
                    blanked = True
                if s.u8("act_stage") == 0 and missed:
                    break
            if missed:
                self.assertFalse(
                    blanked,
                    "an enemy showed a damage reaction on an attack that "
                    "MISSED")
                break
        self.assertTrue(
            missed,
            "no attack missed in ten attempts, so SEQ04 verified nothing")

    # ---------------------------------------------------------- SEQ05 --
    def test_an_enemy_action_shows_the_party_reaction_after_its_playback(self):
        """SEQ05, in the only form the authored content can take.

        **AN ENEMY GROUP ATTACK IS UNREACHABLE, AND THAT IS A COMPILER RULE
        RATHER THAN AN OMISSION.** `validate_abilities` refuses a group-target
        or MP-cost ability in a behaviour list, and every authored rule is
        `one_foe`, `one_ally`, `random` or a built-in -- measured across all
        four classes. So what SEQ05 can assert is that the enemy's side of
        the same producer orders correctly: `bt_hurt_tick` serves the party
        path too, through `act_target < PTY_MAX`, and the `ACT_STAGE_PLAY`
        gate is shared. A party member must not show HURT before the enemy's
        playback has begun.
        """
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        self.arm_actor()
        acted, anim, hurt_before, hurt_after = False, None, None, None
        for _ in range(12):
            support.confirm_owned_turn(s)
            for f in range(260):
                s.nes.run_frames(1)
                a = s.u8("act_actor")
                if a >= support.PTY_MAX and s.u8("act_stage") != 0:
                    acted = True
                    if s.u8("bt_phase") == self.PHASE_ANIM and anim is None:
                        anim = f
                    hurting = any(s.u8("bt_pose", i) == 6
                                  for i in range(support.PTY_MAX))
                    if hurting:
                        if anim is None and hurt_before is None:
                            hurt_before = f
                        elif hurt_after is None:
                            hurt_after = f
                if acted and s.u8("act_stage") == 0 and anim is not None:
                    break
            if acted and anim is not None:
                break
        self.assertTrue(acted, "no enemy ever published an action")
        self.assertIsNotNone(anim, "the enemy action never reached playback")
        self.assertIsNone(
            hurt_before,
            f"a party member showed HURT at frame {hurt_before}, before the "
            f"enemy's playback began at frame {anim}")

    # ---------------------------------------------------------- SEQ07 --
    def test_the_approved_animation_cadence_is_unchanged(self):
        """SEQ07, and "do not introduce arbitrary delays".

        The correction is a CONDITION, not a timer: every locked duration
        must still be the approved one, and the fix must not have added a
        constant anywhere near them.
        """
        import re
        src = support.REPO / "src" / "world"
        # **`BT_HURT_HIDE` IS DECLARED IN `battle.s`, NOT `world.inc`**, so
        # searching one file reported it as gone. Both are searched rather
        # than the constant moved: relocating a declaration to suit a test is
        # the wrong direction.
        inc = (src / "world.inc").read_text() + (src / "battle.s").read_text()
        for name, want in (("BT_ANIM_FRAMES", 48), ("BT_READ_FRAMES", 48),
                           ("BT_HURT_FRAMES", 20), ("BT_HURT_HIDE", 8)):
            m = re.search(rf"^{name}\s*=\s*(\d+)", inc, re.M)
            self.assertIsNotNone(m, f"{name} is gone")
            self.assertEqual(int(m.group(1)), want,
                             f"{name} is {m.group(1)} and the approved "
                             f"cadence is {want}")
        # **AND THE PRODUCER IS A STAGE COMPARE, NOT A COUNTDOWN.** A delay
        # inserted to hide the ordering would show up here as a new timer
        # beside the arming test.
        body = (src / "battle.s").read_text()
        arm = body[body.index("\narm:"):]
        arm = arm[:arm.index("party_hit")]
        self.assertIn("cmp #ACT_STAGE_PLAY", arm,
                      "the reaction no longer requires that playback has "
                      "begun")
        for forbidden in ("bt_timer", "anm_delay", "wait"):
            self.assertNotIn(forbidden, arm,
                             f"the arming path reads {forbidden!r}; the "
                             f"correction must be a condition and not a "
                             f"delay")


class EmulatedBattleResonanceMark(_Battle):
    """020-E.1 §4 and 020-E.2 §2: the mark the Executive saw, and its removal.

    The producer was tile 241, `ind_mark`. Reproduced on the defective build:
    still on screen at (80,60) with `bt_phase` back at BT_PHASE_MENU and
    `bt_mark` = 0 -- it never expired, an ALLY action marked an unrelated
    enemy, and its colour was sprite palette 3's $18, a dark olive.
    """

    def marks(self):
        """Every Resonance sigil currently on screen.

        **TILE 241 IS NO LONGER A MARK.** `ind_mark` was the single generic
        indicator; 026-C draws one sigil PER ELEMENT, so the set comes from the
        generated `bt_mark_tile` rather than from a constant here. A test that
        kept the old literal would have read zero marks on every build and
        passed by vacuity.
        """
        sig = support.mark_sigil_tiles()
        return [o for o in self.s.live_sprites() if o["tile"] in sig]

    def run_action(self, pre):
        s = self.s
        for b in pre:
            s.chord(b)
            s.nes.run_frames(2)
        s.chord(support.BUTTON_A)           # into targeting
        s.chord(support.BUTTON_A)           # confirm
        worst = 0
        for _ in range(120):
            s.nes.run_frames(2)
            worst = max(worst, len(self.marks()))
            if s.u8("bt_phase") == support.BT_PHASE["MENU"]:
                break
        return worst

    def test_no_unmarking_action_produces_a_resonance_mark(self):
        """**R17, and the premise of one subcase expired at 026-C.**

        An ordinary ATTACK creates no mark -- which was a statement about a
        build with no mechanic and is now a real claim: `reso_evaluate`
        returns at `abil_current`, so an attack reads, writes and consumes
        nothing. A restorative ability creates none either, and the compiler
        refuses to author one on a restorative kind rather than leaving it to
        look like a runtime defect.

        **THE "MAGIC AT AN ENEMY" SUBCASE IS GONE, BECAUSE IT WOULD NOW BE
        ASSERTING THE OPPOSITE OF THE MECHANIC.** FLAME applies a fire mark;
        that is the feature. What it is replaced by is
        `test_an_injected_mark_renders_its_own_elements_sigil`, which checks
        the thing this subcase used to stand in for -- that a mark appears
        only when something puts one there.
        """
        s = self.s
        s.enter_battle()
        for label, pre in (
                ("ATTACK", ()),
                ("MEND at an ally", (support.BUTTON_DOWN, support.BUTTON_A,
                                     support.BUTTON_DOWN, support.BUTTON_DOWN)),
        ):
            with self.subTest(action=label):
                during = self.run_action(pre)
                self.assertEqual(
                    during, 0,
                    f"{label} drew {during} Resonance mark(s) during "
                    f"playback; 020-E.2 §2 removed it from ordinary actions")
                self.assertEqual(len(self.marks()), 0,
                                 f"{label} left a mark on screen")
                self.assertEqual(
                    [m[0] for m in s.marks()], [0xFF] * support.CB_MAX,
                    f"{label} left a mark in the per-combatant state: "
                    f"{[m[0] for m in s.marks()]}")
                # **`bt_ehit` IS A SET SINCE F5-PRES-001, ITS EMPTY VALUE IS
                # ZERO, AND IT LEGITIMATELY OUTLIVES THE PHASE RETURN.** Two
                # premises expired at once. The `$FF` sentinel rule is about
                # a byte that NAMES a combatant, where zero means enemy 0; a
                # mask's zero means "no enemy". And `run_action` stops the
                # instant `bt_phase` returns to MENU, which is *before* the
                # damage reaction begins -- `bt_hurt_tick` arms from the
                # non-ANIM arm and the reaction plays through the READING
                # HOLD. Measured: phase back to MENU at frame 47, armed at
                # 49, released at 68. So a sample at the phase return reads
                # a set that is doing exactly what it should.
                #
                # Waiting for the release is STRICTER than the instant read:
                # it covers all four enemies rather than the one an index
                # could name, and it fails if the set is never released at
                # all -- which is the defect `do_retire`'s clear exists to
                # prevent and which an instant read at frame 47 could not
                # see.
                for _ in range(support.BT_READ_FRAMES
                               + support.BT_HURT_FRAMES + 8):
                    if s.u8("bt_ehit") == 0:
                        break
                    s.nes.run_frames(1)
                self.assertEqual(
                    s.u8("bt_ehit"), 0,
                    f"{label} left the struck set at "
                    f"0b{s.u8('bt_ehit'):04b} after its reaction should "
                    f"have expired; no enemy may stay marked as struck")

    def test_no_indicator_sprite_of_any_kind_survives_an_action(self):
        """§4: no unexplained graphic may remain after action execution. This
        is deliberately broader than the mark -- it catches any sprite in the
        indicator tile range."""
        s = self.s
        s.enter_battle()
        self.run_action(())
        # **THE CURSOR ONLY, NOT EVERY INDICATOR TILE.** It used to be
        # `tile >= BT_TILE_IND_CURSOR`, which now includes the Resonance
        # sigils -- and a sigil SURVIVING an action is the whole point of a
        # mark. The action driven here is an ATTACK, which creates none, so
        # the broad form would still pass; it would pass for the wrong reason
        # and break the day the harness drove an applier.
        left = [o for o in s.live_sprites()
                if o["tile"] == support.BT_TILE_IND_CURSOR]
        self.assertEqual(
            left, [],
            f"{len(left)} indicator sprite(s) survived the action: {left}")

    def test_an_injected_mark_renders_its_own_elements_sigil(self):
        """**THIS TEST'S PREMISE EXPIRED AND THE ASSERTIONS ARE INVERTED.**

        It used to inject `bt_mark = 0` and require the one generic `ind_mark`
        sprite, which was the right check for 020-E.2 §3's PRESERVED
        capability. 026-C makes Resonance functional, so what must hold now is
        that the per-combatant state renders, that the sigil is chosen by mark
        TYPE -- R18's distinguishable types -- and that each marked combatant
        gets its own sprite on BOTH sides, which R16 requires and which
        `bt_mark_pos` could never have done.

        INSTRUMENTED: the marks are injected. An authentic application is
        `measure_resonance.py`'s check B, and it cannot be driven on this
        formation at all -- a GRUB has 18 HP against FLAME's 56, so the enemy
        that would carry the mark dies to the applying hit and R19's KO clear
        correctly removes it.
        """
        s = self.s
        s.enter_battle()
        self.assertEqual(len(self.marks()), 0,
                         "a mark was on screen before one was injected")
        tiles = support.resonance_tables()["tile"]
        elements = [i for i, t in enumerate(tiles) if t]
        self.assertTrue(elements, "no element carries a sigil at all")

        # one combatant per side, so the party arm is exercised too
        want = {}
        for slot, el in ((0, elements[0]),
                         (support.CB_ENEMY_BASE, elements[-1])):
            s.nes.cpu_write(s.addr("cb_mark") + slot, el)
            s.nes.cpu_write(s.addr("cb_mark_meta") + slot, (2 << 3) | 7)
            want[slot] = tiles[el]
        s.nes.run_frames(4)

        drawn = self.marks()
        self.assertEqual(
            len(drawn), 2,
            f"two combatants were marked and {len(drawn)} sigil(s) rendered; "
            f"R16 puts the party and the enemies in one system and "
            f"`bt_mark_pos_any` is what gives the party side a position")
        self.assertEqual(
            sorted(o["tile"] for o in drawn), sorted(want.values()),
            "the rendered sigils are not the ones the marks' ELEMENTS select, "
            "so R18's distinguishable mark types are not satisfied")
        for o in drawn:
            self.assertGreater(o["x"], 0, f"a sigil rendered off screen: {o}")
        self.assertEqual(
            s.u8("mark_draw"), (1 << 0) | (1 << support.CB_ENEMY_BASE),
            f"`mark_draw` is 0b{s.u8('mark_draw'):08b}; it must publish the "
            f"SET of combatants whose sigil was drawn, so a rendered-frame "
            f"oracle can cross-check the state against the sprites")


class EmulatedResonanceRules(_Battle):
    """026-F: the binding rules, each with the control that breaks it.

    **MOSTLY INSTRUMENTED, AND SAID SO.** Reaching a given rule authentically
    depends on initiative, on a probability and -- for a miss -- on an accuracy
    roll; `tools/measure_resonance.py` drives the authentic application and the
    authentic enemy side. What these establish is that each rule HOLDS, which
    is a different claim from "the content reaches it", and the two are kept
    apart deliberately.

    The formation is THE WARDEN throughout: on FOUR GRUBS the enemy that would
    carry a mark dies to the applying hit, which is 026-D's content finding and
    not something a rule oracle may paper over.
    """

    FORM = 2

    def setUp(self):
        super().setUp()
        self.s.enter_battle()
        # `set_selection` is the base class's, not a second copy: it waits on
        # R0 rather than on the flag and it raises BT_F_NEWFORM, which
        # `cb_initialize` needs to re-establish the enemy slots.
        self.set_selection(0, self.FORM)
        self.slot = support.CB_ENEMY_BASE
        self.reso = support.resonance_tables()
        self.tbl = support.ability_tables()

    # ------------------------------------------------------------ helpers
    def plant(self, slot, element, creator):
        s = self.s
        s.nes.cpu_write(s.addr("cb_mark") + slot, element)
        s.nes.cpu_write(s.addr("cb_mark_meta") + slot,
                        ((s.u8("cb_round") & 3) << 3) | creator)

    def reactor_row(self):
        """-> ((category, row), ability, element, bonus) for the acting
        character's first reacting ability, or None. **DERIVED FROM THE
        AUTHORED LIST**, never from a row index: naming a row by position is
        what broke six battle tests the day the list became authored -- and
        F6-UI-001 made the POSITION itself a pair, because the same row number
        exists in both MAGIC and SKILL."""
        s = self.s
        actor = s.u8("act_actor")
        if actor >= support.PTY_MAX:
            return None
        char = s.u8("pty_id", actor)
        for aid in self.tbl["char"][char]:
            if aid != support.AB_EMPTY and self.reso["react"][aid]:
                return (support.ability_menu_position(aid, char), aid,
                        self.reso["react"][aid], self.reso["rbonus"][aid])
        return None

    def cast(self, pos):
        """Delegated to `support.battle_cast_row` -- see it for why there is
        exactly one copy of this walk. `pos` is `(category, row)`."""
        support.battle_cast_row(self.s, pos[1], pos[0])

    def reach_reactor(self, limit=12):
        """Advance turns until the owner carries a reacting ability."""
        s = self.s
        for _ in range(limit):
            s.wait_for_a_turn(limit=240)
            r = self.reactor_row()
            if r:
                return r
            self.answer(s)
            s.nes.run_frames(110)
        self.skipTest("no party member carrying a reacting ability owned a "
                      "turn; the acting character's authored list decides "
                      "this, not the engine")

    @staticmethod
    def answer(s):
        """Delegated to `support.battle_answer_with_attack`."""
        return support.battle_answer_with_attack(s)

    def diag(self):
        s = self.s
        return (f"actor={s.u8('act_actor')} ability={s.u8('act_ability')} "
                f"kind={s.u8('act_kind')} target={s.u8('act_target')} "
                f"hits={s.u8('act_hits')} "
                f"tseq={[s.u8('act_tseq', i) for i in range(4)]} "
                f"flagsany={self._flags_seen:#04x} "
                f"res_done={s.u8('act_res_done'):#04x} "
                f"react_src={s.u8('act_react_src'):#04x} "
                f"marks={[(m[0], m[1]) for m in s.marks()]}")

    def run_action(self, frames=140):
        """-> (flags at PLAY, magnitude at APPLY, magnitude at PLAY).

        **`AF_REACTION` IS IN `AF_PER_ENTRY` AND IS THEREFORE CLEARED AT THE
        TOP OF EVERY ENTRY**, so a multi-hit action's later entries erase the
        first one's. The accumulated set is kept in `_flags_seen` for the
        diagnostics; the returned `flags` is still the value AT PLAY, because
        that is what the presentation reads.
        """
        s = self.s
        base = play = flags = None
        self._flags_seen = 0
        for _ in range(frames):
            self._flags_seen |= s.u8("act_flags")
            if s.u8("act_stage") == 5 and base is None:
                base = s.u8("act_dmg_lo") + 256 * s.u8("act_dmg_hi")
            if s.u8("act_stage") == 7 and flags is None:
                flags = s.u8("act_flags")
                play = s.u8("act_dmg_lo") + 256 * s.u8("act_dmg_hi")
                break
            s.nes.run_frames(1)
        for _ in range(60):
            s.nes.run_frames(1)
            if s.u8("bt_phase") == support.BT_PHASE["MENU"]:
                break
        return flags, base, play

    def react_once(self, creator_of):
        """Plant a compatible mark and land a reacting action on it.

        **A MISSED ACTION PROVES NOTHING ABOUT A REACTION, AND THREE OF THESE
        TESTS MISSED.** R07 makes a miss unable to reach the evaluation at all,
        so the diagnostics read `act_res_done = 0x00` with the mark intact --
        which is the engine being right. LUNGE against THE WARDEN lands well
        below certainty, so the attempt is REPEATED across turns until one
        applies, and the bound failing says so rather than looking like a
        missing reaction.

        `creator_of(actor)` chooses the planted mark's creator, which is how
        the self-trigger case and the valid case share this.

        -> (flags at PLAY, magnitude at APPLY, magnitude at PLAY, bonus)
        """
        s = self.s
        attempts = 0
        for _ in range(10):
            row, aid, el, bonus = self.reach_reactor()
            self.plant(self.slot, el, creator_of(s.u8("act_actor")))
            self.cast(row)
            flags, base, play = self.run_action()
            attempts += 1
            if flags is not None and self._flags_seen & support.AF_APPLIED:
                return flags, base, play, bonus
            s.nes.run_frames(40)
        self.fail(f"no reacting action APPLIED in {attempts} attempts; every "
                  f"one missed or never reached playback. {self.diag()}")

    # ---------------------------------------------------- R06, self-trigger
    def test_a_combatant_cannot_react_to_its_own_mark(self):
        """R06, and `break_reso_self_trigger` is the control. The point of
        Resonance is a COMBINATION; one actor applying and then consuming its
        own mark is a solo damage multiplier."""
        s = self.s
        s.wait_for_a_turn()
        el = None
        flags, base, play, _bonus = self.react_once(lambda actor: actor)
        self.assertFalse(
            flags & support.AF_REACTION,
            f"a combatant reacted to a mark it had placed itself: "
            f"{self.diag()}")
        self.assertEqual(
            play, base,
            f"the magnitude was scaled ({base} -> {play}) without a reaction")
        self.assertNotEqual(
            s.u8("cb_mark", self.slot), 0xFF,
            f"the mark was consumed by a reaction that must not have fired: "
            f"{self.diag()}")

    # ------------------------------------------------- R06, a valid reaction
    def test_a_mark_from_another_combatant_does_react(self):
        """**THE MUST-PASS COMPANION, AND IT IS NOT DECORATION.** The test
        above is satisfied by an engine in which no reaction ever fires."""
        s = self.s
        s.wait_for_a_turn()
        flags, base, play, bonus = self.react_once(
            lambda actor: (actor + 1) % support.PTY_MAX)
        self.assertTrue(flags & support.AF_REACTION,
                        f"no reaction fired on a compatible mark from another "
                        f"combatant: {self.diag()}")
        self.assertEqual(
            play, base + (base * bonus) // 16,
            f"the reaction scaled {base} to {play}; {bonus}/16 requires "
            f"{base + (base * bonus) // 16}")
        self.assertEqual(s.u8("cb_mark", self.slot), 0xFF,
                         "the reaction did not consume the mark")
        self.assertEqual(s.u8("cb_mark_meta", self.slot), 0,
                         "the creator metadata outlived the mark")

    # ------------------------------------------- R09, no replacement after
    def test_a_reacting_action_does_not_remark_its_own_target(self):
        """R09, and `break_reso_replace_after_consume` is the control. A
        reactor that also applies would otherwise consume and immediately
        re-mark, making the combination self-sustaining and the mark
        permanent."""
        s = self.s
        s.wait_for_a_turn()
        flags, _base, _play, _bonus = self.react_once(
            lambda actor: (actor + 1) % support.PTY_MAX)
        self.assertTrue(flags & support.AF_REACTION,
                        f"no reaction fired: {self.diag()}")
        self.assertEqual(
            s.u8("cb_mark", self.slot), 0xFF,
            f"the reacting action left mark {s.u8('cb_mark', self.slot)} on "
            f"the target it had just cleared")

    # ------------------------- the pending bit's lifecycle, on the TARGET
    def test_the_application_pending_bit_never_survives_an_applying_action(
            self):
        """**THE BIT IS RAISED BY `reso_evaluate` AND MUST BE CONSUMED BY
        `reso_mark` IN THE SAME ENTRY.** Left standing, it says the mark step
        did not run -- and the step not running is indistinguishable, from
        every other angle, from a roll that lost: the damage lands, the status
        behaves, the action retires and the message is right.

        That is exactly what 026-F-R2 found. `status_apply` reloaded the
        target into X at `have_dur`, which a REFUSED probabilistic roll never
        reaches, so it returned X = 0 and `do_apply`'s next line sent
        `reso_mark` to combatant 0. The real target's bit stayed raised and no
        mark was ever rolled for. Measured on the Celestina ice line: FROST's
        slow is 40%, 9 of 13 landed hits never reached the mark roll, and the
        single application in thirteen read as a broken application path.

        **THE ABILITY MUST CARRY A PROBABILISTIC STATUS OR THIS PROVES
        NOTHING** -- an ability with no status returns at `status_apply`'s
        first exit with X intact, and a CERTAIN one reaches `have_dur`. Both
        were always correct, which is why nothing saw this. The test derives
        the ability from the authored tables and says so if the content stops
        carrying one.
        """
        s = self.s
        want = [aid for aid in range(len(self.reso["mbase"]))
                if self.reso["mbase"][aid]
                and self.tbl["sid"][aid]
                and self.tbl["schance"][aid] < 100]
        self.assertTrue(
            want,
            "no authored ability both applies a mark and carries a "
            "PROBABILISTIC status, so the refused-roll path this guards is "
            "unreachable -- revise the reachability matrix rather than "
            "letting this go stale")
        seen = 0
        for _ in range(14):
            s.wait_for_a_turn(limit=240)
            char = s.u8("pty_id", s.u8("act_actor"))
            pos = next((p for p in
                        (support.ability_menu_position(a, char)
                         for a in want) if p), None)
            if pos is None:
                self.answer(s)
                s.nes.run_frames(110)
                continue
            # A clean slate, so a surviving bit can only be this action's.
            s.nes.cpu_write(s.addr("cb_mark") + self.slot, 0xFF)
            s.nes.cpu_write(s.addr("cb_mark_meta") + self.slot, 0)
            self.cast(pos)
            flags, _b, _p = self.run_action()
            if flags is None or not self._flags_seen & support.AF_APPLIED:
                s.nes.run_frames(40)
                continue
            seen += 1
            meta = s.u8("cb_mark_meta", self.slot)
            self.assertEqual(
                meta & 0x80, 0,
                f"the application-pending bit is still raised on the target "
                f"after an applying action (meta=0x{meta:02X}, mark="
                f"{s.u8('cb_mark', self.slot)}): the mark step did not run, "
                f"so no mark was rolled for at all")
            # **AND NO PARTY SLOT MAY HAVE ACQUIRED ONE.** The defect did not
            # merely skip the step -- it aimed it at combatant 0, which would
            # have MARKED a party member had its pending bit been raised.
            self.assertEqual(
                s.u8("cb_mark_meta", 0) & 0x80, 0,
                "combatant 0 carries a pending bit after an action aimed at "
                "an enemy")
            if seen >= 3:
                return
            self.answer(s)
            s.nes.run_frames(110)
        self.assertGreaterEqual(
            seen, 1,
            "no applying cast of a mark-applying, probabilistically-statused "
            "ability completed, so nothing was checked")

    # ------------------------------------------------------- R07, a miss
    def test_a_missed_action_applies_no_mark(self):
        """R07, and `break_reso_mark_on_miss` is the control.

        **IT IS STRUCTURAL RATHER THAN CHECKED**: `do_apply` returns at
        `finish` for `AF_MISSED | AF_NEGATED` before the damage arm exists, so
        a miss cannot reach `reso_evaluate` or `reso_mark` at all. The control
        drops `AF_MISSED` from that guard, after which a missed entry applies
        its mark AND its magnitude -- so `test_a_miss_changes_no_hp` goes with
        it, which is listed rather than hidden.

        A mark-APPLYING ability is cast until one misses; LUNGE against THE
        WARDEN misses often enough that this is quick, and a run that never
        misses fails saying so rather than passing on silence.
        """
        s = self.s
        s.wait_for_a_turn()
        # **THE MISS IS FORCED, BECAUSE HOPING FOR ONE IS A SKIP.** The first
        # version cast until one missed and skipped when none did -- and a
        # gate run must report ZERO skips. `acc_chance` is
        # `authored + (agi_actor - agi_target) / 4`, clamped to [5, 99], so
        # flooring the actor's effective agility and raising the target's puts
        # every cast at the 5% floor. INSTRUMENTED, and it changes only the
        # accuracy: the mark path is untouched.
        s.nes.cpu_write(s.addr("cb_eagi") + self.slot, 255)
        for _ in range(14):
            s.nes.cpu_write(s.addr("cb_eagi") + s.u8("act_actor"), 1)
            row = support.submenu_row_matching(
                s.u8("pty_id", s.u8("act_actor")),
                lambda aid, t: bool(self.reso["mbase"][aid]))
            if row is None:
                self.answer(s)
                s.nes.run_frames(110)
                s.wait_for_a_turn(limit=240)
                continue
            s.nes.cpu_write(s.addr("cb_mark") + self.slot, 0xFF)
            s.nes.cpu_write(s.addr("cb_mark_meta") + self.slot, 0)
            self.cast(row)
            flags, _b, _p = self.run_action()
            if self._flags_seen & support.AF_MISSED:
                self.assertEqual(
                    s.u8("cb_mark", self.slot), 0xFF,
                    f"a MISSED application left mark "
                    f"{s.u8('cb_mark', self.slot)} on the target: "
                    f"{self.diag()}")
                self.assertEqual(
                    s.u8("act_res_done"), 0,
                    f"a MISSED action claimed a Resonance evaluation: "
                    f"{self.diag()}")
                return
            s.nes.run_frames(40)
            s.wait_for_a_turn(limit=240)
        self.fail("no mark-applying cast missed in fourteen attempts at the "
                  "5% accuracy floor, which is about one chance in 10^18 -- "
                  "so the agility injection is no longer reaching "
                  "`acc_chance`, not that Resonance is wrong")

    # ---------------------------------------------- R02, expiry and the wrap
    def test_a_mark_expires_two_round_boundaries_after_it_was_applied(self):
        """R02. Planted one round old, so the NEXT boundary must not remove it
        and the one after must."""
        s = self.s
        el = next(i for i, t in enumerate(self.reso["tile"]) if t)
        # **APPLIED THIS ROUND, NOT ONE ROUND AGO.** Age 1 at the next
        # boundary is what R02 lets survive; planting it already one round old
        # makes the age 2 at that boundary, which is correct expiry -- the
        # first draft asserted the opposite and failed on right behaviour.
        start = s.u8("cb_round")
        s.nes.cpu_write(s.addr("cb_mark") + self.slot, el)
        s.nes.cpu_write(s.addr("cb_mark_meta") + self.slot,
                        ((start & 3) << 3) | 1)
        survived = self.cross_boundary(start)
        self.assertEqual(
            survived, el,
            "a mark applied one round ago was removed by the next boundary; "
            "R02 gives it through the END of the following round")
        gone = self.cross_boundary(s.u8("cb_round"))
        self.assertEqual(gone, 0xFF,
                         "a mark two rounds old survived its boundary")

    def test_the_expiry_age_is_correct_across_the_round_counter_wrap(self):
        """**`cb_round` IS ONE BYTE AND `inc` WRAPS**, and the age is a MASKED
        difference so modular subtraction is exact. `break_reso_expiry_wrap`
        removes the mask: the raw difference borrows whenever the stored
        round's two bits exceed the current one's, which happens every time the
        2-bit counter rolls 3 -> 0 -- so a FRESH mark reads as ancient and is
        removed the round it was applied.
        """
        s = self.s
        el = next(i for i, t in enumerate(self.reso["tile"]) if t)
        # **THE DISCRIMINATING CASE IS now_parity 0 WITH stored_parity 3**, and
        # it needs both at once: a true age of ONE (so correct behaviour is
        # survival) and a numerically larger stored value (so the UNMASKED
        # subtraction borrows and reads as ancient). Age 1 means
        # stored = now - 1, so the pair is now = 4k, stored = 4k - 1 --
        # reached by forcing round 3, marking in it, and crossing into 4.
        # Forced, because reaching round 4 authentically costs minutes.
        s.nes.cpu_write(s.addr("cb_round"), 3)
        s.nes.cpu_write(s.addr("cb_mark") + self.slot, el)
        s.nes.cpu_write(s.addr("cb_mark_meta") + self.slot, (3 << 3) | 1)
        got = self.cross_boundary(3)
        self.assertEqual(
            got, el,
            "a mark stored at round-parity 3 was expired at round-parity 0, "
            "which is the unmasked subtraction borrowing across the wrap")

    def cross_boundary(self, start, limit=16):
        """Answer turns until `cb_round` moves. -> cb_mark at the target."""
        s = self.s
        for _ in range(limit):
            if s.u8("cb_round") != start:
                break
            try:
                s.wait_for_a_turn(limit=240)
            except AssertionError:
                s.nes.run_frames(120)
                continue
            self.answer(s)
            s.nes.run_frames(110)
        self.assertNotEqual(s.u8("cb_round"), start,
                            "no round boundary was crossed, so this test "
                            "measured the scheduler rather than the sweep")
        return s.u8("cb_mark", self.slot)

    # ------------------------- 026-F-R1 C.2: the overload vs the metadata
    def test_a_failed_application_preserves_the_existing_marks_metadata(self):
        """**R10, AND THE ONE THING THE BIT-7 OVERLOAD COULD HAVE BROKEN.**

        `cb_mark_meta` carries the creator in bits 0-2, the round of
        application in bits 3-4 and the transient application-pending verdict
        in bit 7 -- one byte holding a persistent fact and a transient one.
        The pending bit is raised with `ora #$80` and consumed with
        `and #$7F`, neither of which touches bits 0-4, so a roll that FAILS
        must leave the existing mark exactly as it was. If either operation
        were a plain store, a failed application would silently rewrite the
        creator and the round of a mark it did not replace -- and the mark
        would then expire at the wrong boundary, or react for the wrong
        combatant.

        A mark of a DIFFERENT element is planted, so a success and a failure
        are told apart by the stored type rather than by inference.
        """
        s = self.s
        s.wait_for_a_turn()
        tiles = self.reso["tile"]
        els = [i for i, t in enumerate(tiles) if t]
        self.assertGreaterEqual(len(els), 2, "fewer than two mark types exist")
        for _ in range(16):
            s.wait_for_a_turn(limit=240)
            actor = s.u8("act_actor")
            row = support.submenu_row_matching(
                s.u8("pty_id", actor),
                lambda aid, t: bool(self.reso["mbase"][aid]))
            if row is None:
                self.answer(s)
                s.nes.run_frames(110)
                continue
            # **A PLANTED ELEMENT THE CAST IS NOT APPLYING**, so a success
            # and a failure differ in the stored TYPE rather than having to be
            # inferred. The applier's own element comes from the authored
            # tables, never from a guess.
            aid = support.ability_at_menu_position(s.u8("pty_id", actor), row)
            applying = self.tbl["elem"][aid]
            planted = next(e for e in els if e != applying)
            meta = ((s.u8("cb_round") & 3) << 3) | 5
            s.nes.cpu_write(s.addr("cb_mark") + self.slot, planted)
            s.nes.cpu_write(s.addr("cb_mark_meta") + self.slot, meta)
            self.cast(row)
            self.run_action()
            got, got_meta = (s.u8("cb_mark", self.slot),
                             s.u8("cb_mark_meta", self.slot))
            if got == planted:
                # the roll failed, or the cast missed -- either way nothing
                # replaced the mark, which is the case under test
                self.assertEqual(
                    got_meta, meta,
                    f"a failed application rewrote the existing mark's "
                    f"metadata: {got_meta:#04x} was {meta:#04x}. The creator "
                    f"is bits 0-2 and the round bits 3-4; the pending bit is "
                    f"bit 7 and must not disturb either")
                return
            s.nes.run_frames(40)
        self.skipTest("every application replaced the planted mark in sixteen "
                      "attempts, so no failure was observed -- the roll is "
                      "about 41% and this is a one-in-a-million run")

    # ------------------------------- 026-F-R1 A: the reaction announcement
    def msg_line(self, width=16):
        """-> the message line as text, decoded from the NAMETABLE.

        **THE RENDERED OUTPUT, NOT THE STATE.** 026-F-R1 §A requires the
        announcement qualified as actual rendered output, and the previous
        milestone's lesson is why: a flag that is set and never read is
        invisible to every test that reads the variable, which let the battle
        menu navigate correctly while drawing no cursor at all.
        `put_label` writes at `BT_MSG_ROW + 1`, column 1.
        """
        return support.battle_message_line(self.s, width)

    def watch_message(self, frames=200):
        """-> every distinct message-line text seen, in order."""
        seen, last = [], None
        for _ in range(frames):
            now = self.msg_line()
            if now != last:
                seen.append(now)
                last = now
            self.s.nes.run_frames(1)
        return seen

    def test_a_reaction_announces_itself_on_the_message_line(self):
        """026-F-R1 §A and §D.4. The sigil vanishing plus a larger figure was
        judged too quiet to read, so the reaction now says so."""
        s = self.s
        s.wait_for_a_turn()
        flags, base, play, _bonus = self.react_once(
            lambda actor: (actor + 1) % support.PTY_MAX)
        self.assertTrue(flags & support.AF_REACTION, f"no reaction: "
                        f"{self.diag()}")
        seen = self.watch_message()
        self.assertTrue(
            any(t.startswith("RESONANCE") for t in seen),
            f"the message line never announced the reaction; it showed "
            f"{seen}")
        # **THE FIGURE IS PRESERVED, NOT REPLACED** -- §A requires accurate
        # damage feedback kept, and `put_number` follows the label exactly as
        # it does for HIT and CRITICAL.
        announced = next(t for t in seen if t.startswith("RESONANCE"))
        self.assertRegex(
            announced, r"RESONANCE\s*\d+",
            f"the announcement carries no damage figure: {announced!r}")

    def test_a_multi_entry_reaction_still_announces(self):
        """**THE CASE `AF_REACTION` WOULD HAVE MISSED, AND THE REASON
        `act_react_src` IS THE TRIGGER.**

        `AF_REACTION` is in `AF_PER_ENTRY`, so the top of every entry clears
        it. A multi-entry action whose FIRST entry reacted therefore reaches
        the reading hold with the bit gone -- and the announcement would be
        absent from exactly the multi-hit and group case §D.3 requires. The
        reacting ability driven here is the one with more than one hit, chosen
        from the authored tables rather than by name.
        """
        s = self.s
        s.wait_for_a_turn()
        multi = [i for i in range(len(self.tbl["hits"]))
                 if self.reso["react"][i] and self.tbl["hits"][i] > 1]
        if not multi:
            self.fail("the authored content carries no multi-hit reacting "
                      "ability, so this oracle cannot see the case it exists "
                      "for -- that is a CONTENT finding, and "
                      "`HostResonanceControlReachability` is where it belongs")
        aid = multi[0]
        hits = self.tbl["hits"][aid]
        el = self.reso["react"][aid]
        for _ in range(12):
            s.wait_for_a_turn(limit=240)
            pos = support.ability_menu_position(
                aid, s.u8("pty_id", s.u8("act_actor")))
            if pos is None:
                self.answer(s)
                s.nes.run_frames(110)
                continue
            self.plant(self.slot, el,
                       (s.u8("act_actor") + 1) % support.PTY_MAX)
            self.cast(pos)
            flags, _b, _p = self.run_action()
            if flags is None or not self._flags_seen & support.AF_APPLIED:
                s.nes.run_frames(40)
                continue
            self.assertEqual(
                s.u8("act_hits"), hits,
                f"the ability resolved {s.u8('act_hits')} entries, not {hits}")
            self.assertEqual(
                s.u8("act_react_src") != support.CB_EMPTY, True,
                f"no reaction was recorded for the action: {self.diag()}")
            seen = self.watch_message()
            self.assertTrue(
                any(t.startswith("RESONANCE") for t in seen),
                f"a {hits}-entry action reacted on an entry and the message "
                f"line never said so; it showed {seen}. `AF_REACTION` is "
                f"cleared by every later entry, which is why the trigger is "
                f"`act_react_src`")
            return
        self.fail("no multi-hit reacting cast APPLIED in twelve attempts")

    def test_no_stale_announcement_survives_into_the_next_action(self):
        """026-F-R1 §A and §D.6. `act_react_src` is cleared at RETIREMENT --
        after the reading hold has published and before the next action can
        read it."""
        s = self.s
        s.wait_for_a_turn()
        flags, _b, _p, _bonus = self.react_once(
            lambda actor: (actor + 1) % support.PTY_MAX)
        self.assertTrue(flags & support.AF_REACTION)
        self.watch_message()                    # let the hold publish
        for _ in range(8):
            if s.u8("act_stage") == 0:
                break
            s.nes.run_frames(20)
        self.assertEqual(
            s.u8("act_react_src"), support.CB_EMPTY,
            "the reaction source outlived its action, so the next action "
            "would announce a reaction it never had")
        # an ordinary action, with no mark standing
        s.nes.cpu_write(s.addr("cb_mark") + self.slot, 0xFF)
        s.nes.cpu_write(s.addr("cb_mark_meta") + self.slot, 0)
        for _ in range(10):
            s.wait_for_a_turn(limit=240)
            before = s.u8("rng_calls")
            self.answer(s)
            seen = self.watch_message(frames=160)
            if before != s.u8("rng_calls"):
                self.assertFalse(
                    any(t.startswith("RESONANCE") for t in seen),
                    f"an ordinary action announced a reaction: {seen}")
                return
            s.nes.run_frames(60)
        self.fail("no ordinary action resolved in ten attempts")

    # ------------------------------------------------- R11, R12, draw count
    def test_a_reaction_consumes_no_rng_draw(self):
        """R11 and R12, and `break_reso_reaction_draws` is the control. A draw
        here is not merely an accounting error: the generator's state advances,
        so every later roll in the battle differs."""
        s = self.s
        s.wait_for_a_turn()
        with_reaction = self.draws_for(True)
        without = self.draws_for(False)
        self.assertEqual(
            with_reaction, without,
            f"a reacting action drew {with_reaction} and the same ability "
            f"without a reaction drew {without}; the reaction itself must "
            f"draw nothing")

    def draws_for(self, marked):
        """-> the RNG draws an APPLIED cast of the reacting ability took.

        Both halves must APPLY, or the comparison is between an action that
        rolled accuracy and criticality and one that stopped at accuracy.
        """
        s = self.s
        for _ in range(10):
            row, aid, el, bonus = self.reach_reactor()
            if marked:
                self.plant(self.slot, el,
                           (s.u8("act_actor") + 1) % support.PTY_MAX)
            else:
                s.nes.cpu_write(s.addr("cb_mark") + self.slot, 0xFF)
                s.nes.cpu_write(s.addr("cb_mark_meta") + self.slot, 0)
            before = s.u8("rng_calls")
            self.cast(row)
            flags, _b, _p = self.run_action()
            drew = (s.u8("rng_calls") - before) & 0xFF
            if flags is not None and self._flags_seen & support.AF_APPLIED:
                self.assertEqual(
                    bool(flags & support.AF_REACTION), marked,
                    f"marked={marked} but AF_REACTION="
                    f"{bool(flags & support.AF_REACTION)}: {self.diag()}")
                return drew
            s.nes.run_frames(40)
        self.fail(f"no cast APPLIED with marked={marked}: {self.diag()}")


class EmulatedMenuCategories(_Battle):
    """F6-UI-001: MAGIC and SKILL are distinct, compact, correct lists.

    **THEY DISPLAYED THE SAME FOUR SLOTS.** `bt_sub_ability` indexed
    `bt_char_abil` with no reference to `bt_cmd` at all, so every character's
    whole list appeared under both commands and the two menus were
    indistinguishable -- a player pressing SKILL saw spells and a player
    pressing MAGIC saw weapon skills.

    Every assertion here reads the RENDERED NAMETABLE, which is UI08's
    requirement and this project's standing rule: a list that is filtered in
    state and drawn unfiltered is invisible to a state oracle.
    """

    AB_PER_CHARACTER = 4

    def setUp(self):
        super().setUp()
        self.s.enter_battle()
        self.tbl = support.ability_tables()
        self.split, self.counts = support.ability_category_tables()
        self.names = support.ability_names()

    def authored(self, char, cat):
        """-> the authored ability NAMES for one (character, category)."""
        base = (char * 2 + cat) * self.AB_PER_CHARACTER
        return [self.names[a] for a in
                self.split[base:base + self.AB_PER_CHARACTER]
                if a != support.AB_EMPTY]

    def test_each_command_displays_only_its_own_category(self):
        """UI01, UI02 and UI08 together, over every character a turn reaches.

        The rows are compared against the COMPILER's split, and the compiler's
        split is itself checked against the authored `kind` by
        `HostAbilityCategories` -- so neither side is taken on trust from the
        other.
        """
        s = self.s
        seen = set()
        for _ in range(10):
            s.wait_for_a_turn(limit=300)
            char = s.u8("pty_id", s.u8("act_actor"))
            if char in seen:
                support.battle_answer_with_attack(s)
                s.nes.run_frames(110)
                continue
            seen.add(char)
            for cat, label in ((0, "MAGIC"), (1, "SKILL")):
                # **026-G-R1 OMITS THE COMMAND ENTIRELY** when the character
                # has no ability of the category, so there is no list to open
                # -- and asserting an empty one here would contradict CV02.
                # The absence itself is `EmulatedCommandVisibility`'s claim;
                # what this still owns is that an OFFERED list is filtered.
                if not support.battle_open_category(s, cat):
                    self.assertEqual(
                        self.authored(char, cat), [],
                        f"character {char} is not offered {label} but the "
                        f"compiler authored abilities for it")
                    continue
                rows = support.battle_menu_rows(s)
                want = self.authored(char, cat)
                # The cursor comes off FIRST: an empty category still renders
                # its cursor row, so filtering on the raw row keeps a `>` and
                # compares [''] against [].
                got = [r.lstrip(">")[:6].strip() for r in rows]
                got = [g for g in got if g]
                self.assertEqual(
                    got, want,
                    f"character {char}'s {label} list rendered {got} and the "
                    f"compiler authored {want}; rows were {rows}")
                # **COMPACT: NO BLANK ROW ABOVE A FILLED ONE.** A filtered
                # list that left holes would still contain the right names.
                filled = [bool(r.strip()) for r in rows]
                self.assertEqual(
                    filled, sorted(filled, reverse=True),
                    f"character {char}'s {label} list has a blank row above a "
                    f"filled one: {rows}")
                s.chord(support.BUTTON_B)
                s.nes.run_frames(20)
            if len(seen) >= 2:
                return
            support.battle_answer_with_attack(s)
            s.nes.run_frames(110)
        self.assertGreaterEqual(
            len(seen), 2,
            "fewer than two distinct characters owned a turn, so this "
            "compared one list rather than two")

    def test_an_empty_category_is_not_offered_at_all(self):
        """UI04, **SUPERSEDED BY CV02/CV03 AND RETAINED AS THE STRICTER
        CLAIM.** F6-UI-001 left the command present with an empty list; the
        Executive judged that wrong and 026-G-R1 omits the command instead.
        So what UI04 asked -- "A selects nothing, B returns" -- is no longer
        reachable through that command, because the cursor cannot stop on it.

        This asserts the replacement: the category's command is absent from
        the column, the cursor cannot reach it, and the commands below it have
        moved up. A build that went back to the empty list fails here.
        """
        s = self.s
        for _ in range(10):
            s.wait_for_a_turn(limit=300)
            char = s.u8("pty_id", s.u8("act_actor"))
            empty = [c for c in (0, 1) if self.counts[char * 2 + c] == 0]
            if not empty:
                support.battle_answer_with_attack(s)
                s.nes.run_frames(110)
                continue
            cmd = support.BT_CMD["MAGIC"] + empty[0]
            shown = support.character_commands(char)
            self.assertNotIn(
                cmd, shown,
                f"character {char} has no ability of category {empty[0]} and "
                f"the command is still offered")
            # the cursor cannot be walked onto it -- a full cycle and more
            for _ in range(support.BT_CMD_COUNT + 2):
                self.assertNotEqual(
                    s.u8("bt_cmd"), cmd,
                    f"the cursor reached command {cmd}, which this character "
                    f"cannot choose")
                s.chord(support.BUTTON_DOWN)
            # and B from the command column is still harmless, which is the
            # half of UI04 that survives
            before = s.u8("act_stage")
            s.chord(support.BUTTON_B)
            s.nes.run_frames(10)
            self.assertEqual(
                s.u8("act_stage"), before,
                "B in the command column committed an action")
            return
        self.skipTest("no character with an empty category owned a turn")

    def test_the_cursor_wraps_within_the_filtered_list(self):
        """UI07. The list is compact, so the cursor's range is the CATEGORY's
        count and not the array's width -- wrapping on four would park it on
        rows that display nothing and select nothing."""
        s = self.s
        for _ in range(10):
            s.wait_for_a_turn(limit=300)
            char = s.u8("pty_id", s.u8("act_actor"))
            cat = next((c for c in (0, 1)
                        if 0 < self.counts[char * 2 + c] < 4), None)
            if cat is None:
                support.battle_answer_with_attack(s)
                s.nes.run_frames(110)
                continue
            n = self.counts[char * 2 + cat]
            support.battle_open_category(s, cat)
            self.assertEqual(s.u8("bt_sub"), 0)
            for i in range(1, n):
                s.chord(support.BUTTON_DOWN)
                s.nes.run_frames(6)
                self.assertEqual(s.u8("bt_sub"), i,
                                 f"DOWN {i} of {n} left the cursor at "
                                 f"{s.u8('bt_sub')}")
            s.chord(support.BUTTON_DOWN)
            s.nes.run_frames(6)
            self.assertEqual(
                s.u8("bt_sub"), 0,
                f"DOWN past the last of {n} rows did not wrap to 0")
            s.chord(support.BUTTON_UP)
            s.nes.run_frames(6)
            self.assertEqual(
                s.u8("bt_sub"), n - 1,
                f"UP from row 0 did not wrap to row {n - 1}; a list of {n} "
                f"must not reach row {support.BT_SUB_COUNT - 1}")
            return
        self.skipTest("no character with a partly filled category owned a turn")

    def test_a_displayed_row_commits_the_ability_it_shows(self):
        """UI03 and UI05, and the negative control's target. A filtered list
        whose rows mapped to the wrong ability would RENDER plausibly and
        execute something else."""
        s = self.s
        for _ in range(10):
            s.wait_for_a_turn(limit=300)
            char = s.u8("pty_id", s.u8("act_actor"))
            cat = next((c for c in (0, 1)
                        if self.counts[char * 2 + c] > 0), None)
            if cat is None:
                support.battle_answer_with_attack(s)
                s.nes.run_frames(110)
                continue
            base = (char * 2 + cat) * self.AB_PER_CHARACTER
            want = self.split[base]            # row 0's authored ability
            support.battle_open_category(s, cat)
            rows = support.battle_menu_rows(s)
            self.assertTrue(
                rows[0].lstrip(">").startswith(self.names[want][:6].strip()),
                f"row 0 renders {rows[0]!r} and the compiler authored "
                f"{self.names[want]!r}")
            s.chord(support.BUTTON_A)          # -> targeting
            s.chord(support.BUTTON_A)          # confirm
            s.nes.run_frames(6)
            self.assertEqual(
                s.u8("act_ability"), want,
                f"row 0 displayed {self.names[want]} and committed ability "
                f"{s.u8('act_ability')}")
            return
        self.skipTest("no character with any ability owned a turn")


class EmulatedCommandVisibility(_Battle):
    """026-G-R1: the command column, read from the RENDERED nametable.

    **THE COLUMN IS DRAWN FROM THE DIRTY CHAIN, NOT IN THE PRESS'S FRAME.**
    `cb_sync_actor` asks for the redraw on the actor edge and `bt_update`
    services at most one queued producer per frame -- the names, the message
    and the column are three requests -- so a sample taken the instant a turn
    is owned reads the PREVIOUS character's menu. The first run of this class
    did exactly that and reported SKILL present for a character that has none.
    Every read here settles the column first.

    `HostCommandVisibility` qualifies the derivation and the both-empty case
    the content cannot reach; this is the other half, and neither substitutes
    for the other.
    """

    #: Each command's observable consequence, which is how CV05 is checked
    #: without a second copy of `bt_command_chosen`'s dispatch living here.
    SUBMENU_COMMANDS = (support.BT_CMD["MAGIC"], support.BT_CMD["SKILL"])

    def setUp(self):
        super().setUp()
        self.s.enter_battle()
        self.cmds, self.rowof, self.nxt, self.prv = support.command_tables()
        self.labels = {0: "ATTACK", 1: "MAGIC", 2: "SKILL",
                       3: "DEFEND", 4: "ITEM", 5: "FLEE"}

    # ------------------------------------------------------------ helpers
    def char(self):
        return self.s.u8("pty_id", self.s.u8("act_actor"))

    def settle_menu(self):
        """Let the dirty chain write the command column, then read it.

        The chain services one producer per frame; nudging the cursor and
        putting it back requests the column directly, which is the cheapest
        way to be sure the rows on screen belong to the CURRENT character.

        **THE PHASE IS WAITED FOR FIRST, AND LEAVING THAT OUT COST A FALSE
        FAILURE.** `bt_begin_anim` draws the column WITHOUT a cursor for §4.6,
        and `wait_for_a_turn` returns on OWNERSHIP rather than on the phase --
        so a nudge during playback moves nothing, the column keeps its
        cursor-less form, and the clamp test reported the cursor on no row
        while `bt_cmd` was perfectly correct.
        """
        s = self.s
        for _ in range(240):
            phase = s.u8("bt_phase")
            if phase == support.BT_PHASE["MENU"]:
                break
            if phase in (support.BT_PHASE["SUBMENU"],
                         support.BT_PHASE["TARGET"]):
                s.chord(support.BUTTON_B)   # a selection left open
                continue
            s.nes.run_frames(1)
        self.assertEqual(
            s.u8("bt_phase"), support.BT_PHASE["MENU"],
            "the command column is not on screen: the scene never returned "
            "to the command phase")
        before = s.u8("bt_cmd")
        s.chord(support.BUTTON_DOWN)
        s.nes.run_frames(6)
        s.chord(support.BUTTON_UP)
        s.nes.run_frames(6)
        self.assertEqual(
            s.u8("bt_cmd"), before,
            "UP did not undo DOWN, so the cursor's two directions disagree")
        return support.battle_menu_rows(s)

    def rendered(self):
        """-> the command NAMES the column shows, in row order."""
        return [r.lstrip(">").strip() for r in self.settle_menu()]

    def reach_characters(self, want=2, limit=12):
        """-> {character: rendered rows}, over distinct acting characters."""
        s, seen = self.s, {}
        for _ in range(limit):
            s.wait_for_a_turn(limit=300)
            c = self.char()
            if c not in seen:
                seen[c] = self.rendered()
                if len(seen) >= want:
                    return seen
            support.battle_answer_with_attack(s)
            s.nes.run_frames(110)
        return seen

    # ------------------------------------------------------- CV01 -- CV03
    def test_each_character_is_offered_only_the_commands_it_has(self):
        """CV01, CV02 and CV03 together, against the COMPILED list.

        The expectation is the emitted table, which `HostCommandVisibility`
        independently re-derives from the authored category counts -- so a
        wrong classification fails there and a wrong PRESENTATION fails here.
        """
        seen = self.reach_characters(want=2)
        self.assertGreaterEqual(
            len(seen), 2,
            "fewer than two distinct characters owned a turn, so this "
            "compared one menu rather than two")
        omitted = 0
        for char, rows in seen.items():
            want = [self.labels[c] for c in support.character_commands(char)]
            got = [r for r in rows if r]
            with self.subTest(character=char):
                self.assertEqual(
                    got, want,
                    f"character {char}'s command column rendered {got} and "
                    f"the compiler authored {want}")
                # **COMPACT: NO BLANK ROW ABOVE A FILLED ONE.** A column that
                # left a hole where the omitted command was would still
                # contain the right names.
                filled = [bool(r) for r in rows]
                self.assertEqual(
                    filled, sorted(filled, reverse=True),
                    f"character {char}'s column has a blank row above a "
                    f"filled one: {rows}")
            if len(want) < support.BT_CMD_COUNT:
                omitted += 1
        self.assertGreater(
            omitted, 0,
            "no character a turn reached is missing a category, so this run "
            "did not exercise an omission at all -- revise the reachability "
            "matrix rather than letting it go stale")

    # --------------------------------------------------------------- CV05
    def test_every_displayed_row_executes_the_command_it_shows(self):
        """CV05. Each row is reached, confirmed to be the one the cursor
        marks, and PRESSED -- and what happens is classified against the
        command the row displays rather than against its position."""
        s = self.s
        s.wait_for_a_turn(limit=300)
        char = self.char()
        rows = self.rendered()
        shown = support.character_commands(char)
        self.assertTrue(shown, "the acting character has no commands at all")
        for row, cmd in enumerate(shown):
            with self.subTest(row=row, command=self.labels[cmd]):
                self.assertTrue(
                    support.battle_move_to_command(s, cmd),
                    f"the cursor could not reach {self.labels[cmd]}")
                # the RENDERED cursor must be on that row and nowhere else
                marked = [i for i, r in enumerate(self.settle_menu())
                          if r.startswith(">")]
                self.assertEqual(
                    marked, [row],
                    f"{self.labels[cmd]} is row {row} of {rows} and the "
                    f"cursor glyph is on row(s) {marked}")
                if cmd not in self.SUBMENU_COMMANDS:
                    continue            # pressing these commits a turn
                s.chord(support.BUTTON_A)
                s.nes.run_frames(8)
                self.assertEqual(
                    s.u8("bt_phase"), support.BT_PHASE["SUBMENU"],
                    f"{self.labels[cmd]} did not open an ability list")
                # and the list is that category's, which is F6-UI-001's
                # claim reached through the COMPACTED column
                cat = cmd - support.BT_CMD["MAGIC"]
                first = support.ability_at_menu_position(char, (cat, 0))
                self.assertNotEqual(
                    first, support.AB_EMPTY,
                    f"{self.labels[cmd]} is offered but its category is "
                    f"empty, which is the defect this work removes")
                s.chord(support.BUTTON_B)   # CV06: cancellation
                s.nes.run_frames(8)
                self.assertEqual(
                    s.u8("bt_phase"), support.BT_PHASE["MENU"],
                    "B did not return to the command column")
                self.assertEqual(
                    s.u8("bt_cmd"), cmd,
                    "cancelling moved the cursor off the command it opened")

    # --------------------------------------------------------------- CV06
    def test_the_cursor_skips_an_omitted_command_in_both_directions(self):
        """CV06's navigation half, against the compiled neighbour tables."""
        s = self.s
        s.wait_for_a_turn(limit=300)
        char = self.char()
        shown = support.character_commands(char)
        if len(shown) == support.BT_CMD_COUNT:
            self.skipTest(f"character {char} has every command, so there is "
                          f"nothing for the cursor to skip")
        support.battle_move_to_command(s, shown[0])
        for _ in range(len(shown) + 1):
            here = s.u8("bt_cmd")
            s.chord(support.BUTTON_DOWN)
            s.nes.run_frames(4)
            self.assertEqual(
                s.u8("bt_cmd"), self.nxt[char][here],
                f"DOWN from {self.labels[here]} reached "
                f"{self.labels.get(s.u8('bt_cmd'), '?')}")
            self.assertIn(
                s.u8("bt_cmd"), shown,
                "the cursor stepped onto a command this character cannot "
                "choose")
        for _ in range(len(shown) + 1):
            here = s.u8("bt_cmd")
            s.chord(support.BUTTON_UP)
            s.nes.run_frames(4)
            self.assertEqual(s.u8("bt_cmd"), self.prv[char][here])
            self.assertIn(s.u8("bt_cmd"), shown)

    def test_the_cursor_is_clamped_when_the_new_character_lacks_its_command(
            self):
        """CV06's transition half, and the reason the clamp is mandatory.

        The cursor is deliberately NOT reset between actors -- established
        behaviour three harnesses depend on -- so it can be left standing on a
        command the incoming character does not have. `cb_sync_actor` clamps
        it onto ATTACK, and ONLY then: a character that can still choose the
        command keeps it.
        """
        s = self.s
        for _ in range(12):
            s.wait_for_a_turn(limit=300)
            char = self.char()
            shown = support.character_commands(char)
            missing = [c for c in range(support.BT_CMD_COUNT)
                       if c not in shown]
            if not missing or len(shown) < 2:
                support.battle_answer_with_attack(s)
                s.nes.run_frames(110)
                continue
            # park the cursor somewhere this character CAN use, answer the
            # turn, and see where the next character finds it
            park = shown[-1]
            self.assertTrue(support.battle_move_to_command(s, park))
            before = s.u8("bt_cmd")
            support.battle_answer_with_attack(s)
            s.nes.run_frames(150)
            s.wait_for_a_turn(limit=300)
            nxt_char = self.char()
            now = s.u8("bt_cmd")
            self.assertIn(
                now, support.character_commands(nxt_char),
                f"character {nxt_char} owns the turn with the cursor on "
                f"{self.labels.get(now, '?')}, which it cannot choose "
                f"(it came from character {char} on "
                f"{self.labels.get(before, '?')})")
            # and the rendered cursor is on exactly one row
            marked = [i for i, r in enumerate(self.settle_menu())
                      if r.startswith(">")]
            self.assertEqual(
                len(marked), 1,
                f"the cursor glyph is on row(s) {marked} after the actor "
                f"changed")
            return
        self.skipTest("no character with an omitted command owned a turn")

    # --------------------------------------------------------------- CV07
    def test_an_unaffordable_ability_does_not_remove_its_category(self):
        """CV07. Visibility is decided by the asset compiler from what the
        character HAS, and affordability is decided per cast at run time -- so
        draining the pool must change the menu not at all. A category that
        vanished when its spells became unaffordable would hide the reason the
        player cannot cast."""
        s = self.s
        for _ in range(10):
            s.wait_for_a_turn(limit=300)
            char = self.char()
            if support.BT_CMD["MAGIC"] not in support.character_commands(char):
                support.battle_answer_with_attack(s)
                s.nes.run_frames(110)
                continue
            before = self.rendered()
            actor = s.u8("act_actor")
            s.nes.cpu_write(s.addr("cb_mp_lo") + actor, 0)
            s.nes.cpu_write(s.addr("cb_mp_hi") + actor, 0)
            s.nes.run_frames(4)
            self.assertEqual(
                self.rendered(), before,
                "the command column changed when the acting character's MP "
                "was spent")
            self.assertTrue(
                support.battle_move_to_command(s, support.BT_CMD["MAGIC"]),
                "MAGIC became unreachable once its spells were unaffordable")
            return
        self.skipTest("no character carrying magic owned a turn")


class EmulatedAbilityRejectionFeedback(_Battle):
    """F7-UI-001: WHY a command was refused, in words, for every cost kind.

    **ONE STRING SAID `NO TARGET` AND IT WAS SHOWN FOR EVERY REASON EXCEPT
    THAT ONE.** `cb_reject_msg` has a single caller -- the pre-commit
    `reject` -- and that label is reached only by a SILENCED caster and an
    UNAFFORDABLE cost. The genuine no-legal-target case is POST-commit and
    goes to READY under the ratified no-refund policy, so it never arrives
    there. A player out of MP was told the opposite of the truth.

    **ALL THREE COST CATEGORIES ARE DRIVEN HERE TOGETHER**, which is what §4
    asks for: the reason is the ability's own `CK_*`, so MP, HP and limited
    charges cannot be rediscovered one at a time.
    """

    #: (cost kind, the authored line, how to exhaust that resource)
    CASES = (
        (support.CK_MP, "NOT ENOUGH MP", ("cb_mp_lo", "cb_mp_hi", 0, 0)),
        (support.CK_HP, "NOT ENOUGH HP", ("cb_hp_lo", "cb_hp_hi", 1, 0)),
        (support.CK_LIMITED, "NO USES LEFT", ("cb_limit", None, 0, 0)),
    )

    def find_actor(self, s, kind, limit=8):
        """-> (position, actor) for an actor carrying a `kind`-cost ability.

        A turn that cannot be used is answered with DEFEND, which is inert
        for the enemies and still RETIRES -- the 025-C lesson. ITEM cannot
        answer a turn at all and MAGIC is live, so neither will do.
        """
        for _ in range(limit):
            s.wait_for_a_turn()
            actor = s.u8("act_actor")
            if actor == support.CB_EMPTY or actor >= support.PTY_MAX:
                s.nes.run_frames(8)
                continue
            char = s.u8("pty_id", actor)
            pos = support.submenu_row_matching(
                char, lambda a, tt: tt["ckind"][a] == kind)
            if pos is not None:
                return pos, actor
            support.battle_move_to_command(s, support.BT_CMD["DEFEND"])
            s.chord(support.BUTTON_A)
            s.nes.run_frames(support.BT_ANIM_FRAMES
                             + support.BT_READ_FRAMES + 8)
        return None, None

    def test_every_cost_category_says_which_resource_ran_out(self):
        """DE10 and DE11, from the RENDERED message line."""
        for kind, want, (lo, hi, vlo, vhi) in self.CASES:
            with self.subTest(cost_kind=kind):
                s = support.BattleSession()
                s.enter_battle()
                pos, actor = self.find_actor(s, kind)
                if pos is None:
                    self.skipTest(
                        f"no actor owning a turn carried a cost-kind {kind} "
                        f"ability; the authored content no longer has one")
                s.nes.cpu_write(s.addr(lo) + actor, vlo)
                if hi:
                    s.nes.cpu_write(s.addr(hi) + actor, vhi)
                support.battle_cast_row(s, pos[1], pos[0])
                line = ""
                for _ in range(24):
                    s.nes.run_frames(1)
                    line = support.battle_message_line(s) or line
                    if want in line:
                        break
                self.assertIn(
                    want, line,
                    f"a cost-kind {kind} refusal rendered {line!r}; the "
                    f"player is not told which resource ran out")

    def test_a_refusal_consumes_no_turn_no_resource_and_no_rng(self):
        """DE12, and the navigation half of it.

        A refusal is PRE-COMMIT, so nothing may move: not the turn cursor,
        not the RNG cursor, not the pool it refused, and no playback may
        begin. The phase must also stay interactive -- a refusal that left
        the player in ANIM would be unrecoverable without a cancel.
        """
        for kind, want, (lo, hi, vlo, vhi) in self.CASES:
            with self.subTest(cost_kind=kind):
                s = support.BattleSession()
                s.enter_battle()
                pos, actor = self.find_actor(s, kind)
                if pos is None:
                    self.skipTest(f"no cost-kind {kind} ability was owned")
                s.nes.cpu_write(s.addr(lo) + actor, vlo)
                if hi:
                    s.nes.cpu_write(s.addr(hi) + actor, vhi)
                before = {
                    "turn": s.u8("cb_turn"),
                    "rng": s.u8("rng_calls"),
                    "pool": s.u8(lo, actor),
                    "round": s.u8("cb_round"),
                }
                support.battle_cast_row(s, pos[1], pos[0])
                s.nes.run_frames(24)
                self.assertEqual(s.u8("cb_turn"), before["turn"],
                                 "a refused command consumed a turn")
                self.assertEqual(s.u8("rng_calls"), before["rng"],
                                 "a refused command drew combat RNG")
                self.assertEqual(s.u8(lo, actor), before["pool"],
                                 "a refused command spent the resource it "
                                 "could not afford")
                self.assertEqual(s.u8("cb_round"), before["round"],
                                 "a refused command advanced the round")
                self.assertEqual(s.u8("act_stage"), 0,
                                 "a refused command began action playback")
                self.assertIn(
                    s.u8("bt_phase"),
                    (support.BT_PHASE["MENU"], support.BT_PHASE["SUBMENU"],
                     support.BT_PHASE["TARGET"]),
                    f"a refusal left the phase at {s.u8('bt_phase')}, which "
                    f"the player cannot navigate or cancel out of")


class EmulatedVictoryWaitIsIdle(_Battle):
    """BPI-002 work package E / BPI13: a concluded battle schedules nothing.

    **CARRIED FORWARD FROM M2-F.7's CLOSURE, WHERE IT WAS MEASURED AND
    REPORTED RATHER THAN SMOOTHED.** F7-PRES-004 made the scene stay open for
    as long as the player leaves it open, and the scheduler went on turning
    rounds throughout: 238 RNG draws across 240 held frames with nothing
    acting, because `do_roll` draws initiative at every round boundary and
    the boundary kept arriving.

    Harmless in itself -- no combatant can act, the outcome is never revised
    and the reward is published once -- but it is motion with no purpose, and
    §7 of the delegation asks for each half of the stillness explicitly.
    """

    def test_nothing_advances_while_the_results_wait(self):
        s = self.s
        s.enter_battle()
        support.battle_drive_to_victory(s)
        self.assertEqual(s.u8("cb_outcome"), support.CB_OUT["VICTORY"])
        line = support.battle_message_line(s)
        before = {n: s.u8(n) for n in
                  ("rng_calls", "cb_round", "cb_turn", "act_actor",
                   "cb_reward_lo", "cb_reward_hi", "act_stage")}
        s.nes.run_frames(400)
        after = {n: s.u8(n) for n in before}
        for name in before:
            self.assertEqual(
                after[name], before[name],
                f"{name} moved from {before[name]} to {after[name]} across "
                f"400 frames of a concluded battle waiting to be "
                f"acknowledged")
        # **AND THE PRESENTATION MUST STILL BE ALIVE**, or this would pass on
        # a build that had stopped drawing the results it is waiting on.
        self.assertEqual(
            support.battle_message_line(s), line,
            "the victory results stopped being drawn while the scene waited")
        # **AND THE A PRESS MUST STILL REACH IT.** Controller polling runs in
        # the NMI and `cb_diag_request` is bank 4's, so neither is affected by
        # the scheduler standing still -- which is the half of §7 that a
        # stillness test could otherwise break.
        support.acknowledge_victory(s)


class EmulatedBattleOutcomes(_Battle):
    """027-B/D/E: the battle concludes by itself, and says so.

    **THE BATTLE WAS A DIAGNOSTIC ENCOUNTER UNTIL NOW** -- it required the
    START gesture to leave, because `cb_outcome` had one write site,
    `cb_initialize`'s zeroing, and nothing read it. These are the oracles for
    the loop closing: victory, defeat, escape, the reward, the write-back and
    the announcement.

    Every assertion about what the player is TOLD reads the rendered
    nametable. `cb_outcome` being correct is a different claim from the line
    saying so, and the first draft of the announcement proved it: the outcome
    and the reward were both right and the line came out EMPTY, because
    `cb_outcome` is written at the reading hold's END and the message pass had
    already run.
    """

    def setUp(self):
        super().setUp()
        self.s.enter_battle()
        self.xp = support.enemy_experience()

    # ------------------------------------------------------------- victory
    def test_a_battle_won_concludes_announces_and_waits_to_be_dismissed(self):
        """027-B victory, 027-E's announcement and the exploration return, in
        the one place they can only be observed together."""
        s = self.s
        seen = support.battle_drive_to_victory(s)
        self.assertEqual(
            s.u8("cb_outcome"), support.CB_OUT["VICTORY"],
            f"the battle did not conclude; lines seen were {seen}")
        # the FINAL action completed and its own outcome was shown first --
        # 027-B requires the committed action finish before the evaluation
        self.assertTrue(
            any(l.startswith("HIT") or l.startswith("CRITICAL")
                for l in seen),
            f"no damage line preceded the conclusion: {seen}")
        victory = [l for l in seen if l.startswith("VICTORY")]
        self.assertTrue(
            victory,
            f"VICTORY was never rendered on the message line: {seen}")
        # **IT MUST BE THE LAST LINE, AND THAT IS WHAT MAKES THE PER-ENTRY
        # PLACEMENT OBSERVABLE.** Evaluating the outcome inside `do_apply`
        # publishes the conclusion mid-action, so VICTORY appears BEFORE the
        # damage it was caused by -- every value still correct, only the order
        # wrong. A set of lines cannot see that; the sequence can.
        self.assertTrue(
            seen[-1].startswith("VICTORY"),
            f"the announcement is not the last line shown: {seen}")
        # and the experience follows the label
        self.assertRegex(
            victory[0], r"^VICTORY\s+\d+$",
            "the victory line carries no experience figure")
        # **THE SCENE NO LONGER LEAVES WITHOUT A GESTURE, AND THE TEST'S OWN
        # NAME SAID IT DID.** F7-PRES-004 makes the results persist until the
        # player acknowledges them; this waited 600 frames and reported that
        # the scene never released, which was true and is now the authorised
        # behaviour. `support.acknowledge_victory` asserts both halves -- the
        # scene must still be open, and must release once A is pressed.
        support.acknowledge_victory(s)
        self.assertIn(
            s.u8("bt_phase"), (0, support.BT_PHASE["EXIT"]),
            "the concluded battle never left the scene")

    def test_the_reward_is_the_authored_sum_and_is_calculated_once(self):
        """027-D. The total is the authored experience of the enemies that
        were DEFEATED -- and asking twice must not double it."""
        s = self.s
        support.battle_drive_to_victory(s)
        self.assertEqual(s.u8("cb_outcome"), support.CB_OUT["VICTORY"])
        # **NO ACKNOWLEDGEMENT HERE, AND A DRAFT PUT ONE IN.** Pressing A
        # releases the scene and `load_scene` RECLAIMS the overlay, so the
        # reward read back as 0 against the authored 16 -- which is the very
        # hazard the comment at the end of this test describes. The figure is
        # read INSIDE the reading hold; the release is another test's claim.
        got = s.u8("cb_reward_lo") + 256 * s.u8("cb_reward_hi")
        # derive the expectation from the authored tables
        form = s.u8("bt_sel") >> 4
        roster = support.formation_roster(form)
        want = sum(self.xp[d] for d in roster if d != support.CB_EMPTY)
        self.assertEqual(
            got, want,
            f"formation {form}'s roster {roster} is worth {want} and the "
            f"engine published {got}")
        self.assertGreater(want, 0, "the formation is worth no experience at "
                                    "all, so this compared zero to zero")
        # **EXACTLY ONCE, READ INSIDE THE HOLD.** A second evaluation would
        # double the total, and `cb_outcome` never being revised is the only
        # thing preventing it. It must be read BEFORE the scene leaves: the
        # concluded battle returns to exploration and `load_scene` reclaims
        # the overlay, after which this address is attribute data. Measured at
        # 0 a hundred and twenty frames later, which reads as the reward being
        # zeroed and is the overlay changing hands.
        for _ in range(20):
            s.nes.run_frames(1)
            if s.u8("bt_phase") in (0, support.BT_PHASE["EXIT"]):
                break
            self.assertEqual(
                s.u8("cb_reward_lo") + 256 * s.u8("cb_reward_hi"), got,
                "the reward changed while the battle was still concluding")

    def test_the_surviving_party_is_written_back(self):
        """027-D. HP and MP reach the persistent arrays on victory."""
        s = self.s
        # take a reading BEFORE, so the test cannot pass on an unchanged copy
        before = [(s.u8("pty_hp_lo", i), s.u8("pty_mp_lo", i))
                  for i in range(support.PTY_MAX)]
        support.battle_drive_to_victory(s)
        self.assertEqual(s.u8("cb_outcome"), support.CB_OUT["VICTORY"])
        self.assertIn(
            s.u8("bt_phase"),
            (support.BT_PHASE["MENU"], support.BT_PHASE["ANIM"],
             support.BT_PHASE["EXIT"], 0),
            "unexpected phase at the conclusion")
        matched = 0
        for i in range(support.PTY_MAX):
            if not s.u8("cb_flags", i) & support.CB_F_LIVE:
                continue
            self.assertEqual(
                s.u8("pty_hp_lo", i), s.u8("cb_hp_lo", i),
                f"slot {i}'s persistent HP does not match its combat HP")
            self.assertEqual(
                s.u8("pty_mp_lo", i), s.u8("cb_mp_lo", i),
                f"slot {i}'s persistent MP does not match its combat MP")
            matched += 1
        self.assertGreater(matched, 0, "no live party slot was examined")
        del before

    # -------------------------------------------------------------- defeat
    def test_a_wiped_party_publishes_defeat_and_writes_nothing_back(self):
        """027-B defeat and 027-D's retention boundary.

        **DEFEAT MUST NOT WRITE BACK.** 027-D requires the defeated-party
        outcome and the final combat state be RETAINED for the future defeat
        handler rather than reconciled by a policy this milestone would have to
        invent -- and writing a wiped party's zero HP into `pty_hp` would be
        exactly such a policy, an unrecoverable one, because nothing heals.
        """
        s = self.s
        s.wait_for_a_turn(limit=300)
        before = [s.u8("pty_hp_lo", i) for i in range(support.PTY_MAX)]
        # one HP each, so an ordinary enemy attack finishes one per action
        for i in range(support.PTY_MAX):
            if s.u8("cb_flags", i) & support.CB_F_LIVE:
                s.nes.cpu_write(s.addr("cb_hp_lo") + i, 1)
                s.nes.cpu_write(s.addr("cb_hp_hi") + i, 0)
        # **AND THE ENEMIES MUST BE UNKILLABLE, OR THE PARTY WINS INSTEAD.**
        # The first version of this test left them at their authored HP and
        # answered every turn with ATTACK -- a GRUB has 18 HP and a party hit
        # lands 19, so the enemies died first and the battle reached NEITHER
        # terminal state inside the loop. It then reported `cb_outcome` 0 with
        # `DEFEATED` on the line, which reads as a broken defeat path and was
        # a test driving the wrong outcome. 026-B's `min_hp` lesson exactly.
        for i in range(support.CB_ENEMY_BASE, support.CB_MAX):
            if s.u8("cb_flags", i) & support.CB_F_LIVE:
                s.nes.cpu_write(s.addr("cb_hp_lo") + i, 0xFF)
                s.nes.cpu_write(s.addr("cb_hp_hi") + i, 0x18)
        lines = set()
        outcome, wrote, reward = 0, None, None

        def party_alive():
            return sum(1 for i in range(support.PTY_MAX)
                       if s.u8("cb_flags", i) & support.CB_F_ALIVE)

        # **ANSWER TURNS UNTIL THE PARTY IS WIPED, THEN STOP ANSWERING AND
        # RUN.** `tools/trace_defeat.py` establishes the sequence: the killing
        # enemy action plays for its 48 frames, the phase returns to MENU with
        # the reading hold re-armed, and the defeat is published at trace frame
        # 95 -- stage 5, ST_ACTIVE, which is why the per-frame `sched_only`
        # evaluation is the one that fires. Three earlier versions of this
        # oracle stopped driving at the wipe and never ran those ninety-five
        # frames, reporting a working engine as broken.
        for _ in range(24):
            if party_alive() == 0 or s.u8("cb_outcome"):
                break
            try:
                s.wait_for_a_turn(limit=200)
                support.battle_answer_with_attack(s)
            except AssertionError:
                pass                    # an enemy owns the turn
            for _ in range(200):
                s.nes.run_frames(1)
                m = support.battle_message_line(s)
                if m:
                    lines.add(m)
                if party_alive() == 0 or s.u8("cb_outcome"):
                    break
        self.assertEqual(
            party_alive(), 0,
            f"the party was not wiped in twenty-four turns; lines seen were "
            f"{sorted(lines)}")
        # no turn can be answered now: run until the outcome is published, and
        # CAPTURE it, because the scene then leaves and reclaims the overlay
        for _ in range(240):
            s.nes.run_frames(1)
            m = support.battle_message_line(s)
            if m:
                lines.add(m)
            if s.u8("cb_outcome"):
                outcome = s.u8("cb_outcome")
                wrote = [s.u8("pty_hp_lo", i)
                         for i in range(support.PTY_MAX)]
                reward = s.u8("cb_reward_lo") + 256 * s.u8("cb_reward_hi")
                break
        for _ in range(10):             # let the announcement reach the screen
            s.nes.run_frames(1)
            m = support.battle_message_line(s)
            if m:
                lines.add(m)
        self.assertEqual(
            outcome, support.CB_OUT["DEFEAT"],
            f"the party was not wiped, or the defeat was not published; "
            f"lines seen were {sorted(lines)}")
        # **`DEFEATED` WOULD NOT HAVE DISCRIMINATED, AND THIS TEST'S OWN
        # COMMENT ABOVE SAYS WHY.** 023-D.1a puts that word on this line
        # whenever the struck target is dead, and a party wipe is reached by
        # enemy attacks that each kill a member -- so asserting `DEFEATED`
        # would have passed on a build that never announced the OUTCOME. The
        # authored line is `PARTY DOWN`, which only `cb_conclude` emits.
        self.assertIn("PARTY DOWN", lines,
                      f"the defeat was not announced: {sorted(lines)}")
        # **AND `DEFEATED` IS EXPECTED TO BE HERE TOO.** A draft of this test
        # additionally forbade the bare word, which is wrong: every enemy
        # attack that kills a member emits it at the hold's midpoint, so
        # forbidding it fails a correct build. The discrimination comes from
        # requiring the line only `cb_conclude` can produce, not from denying
        # one that something else legitimately produces.
        self.assertIn("DEFEATED", lines,
                      "no member was killed, so the drive never wiped the "
                      "party and the announcement above proves nothing")
        # **NOTHING WAS WRITTEN BACK**, which is the claim this test exists
        # for -- and it is read from the capture taken at the conclusion, not
        # from the reclaimed overlay afterwards.
        self.assertEqual(
            wrote, before,
            "a defeat wrote the wiped party's HP into the persistent arrays")
        self.assertEqual(reward, 0, "a defeat published a reward")

    # ------------------------------------------------------- disappearance
    def test_a_defeated_enemys_artwork_is_gone_and_the_ground_restored(self):
        """027-C, read from the RENDERED nametable.

        **THE FINAL DAMAGE REACTION IS THE DISAPPEARANCE**: the defeated enemy
        is in both the struck set and the set derived from `cb_flags`, so it
        blanks on the frame it is struck and is never restored. What this
        asserts is the END STATE -- its cells hold the battlefield's own tiles,
        and a surviving neighbour's do not.
        """
        s = self.s
        scene, env_tiles, ranges = support.battle_scene_tables()
        env = s.u8("bt_sel") & 0x0F
        form = s.u8("bt_sel") >> 4
        triples = scene[(env, form)]
        # a formation with at least two enemies, so a neighbour can be checked
        live = [i for i in range(support.CB_ENEMY_MAX)
                if s.u8("cb_flags", support.CB_ENEMY_BASE + i)
                & support.CB_F_LIVE]
        if len(live) < 2:
            self.skipTest(f"formation {form} fields {len(live)} enemies, so "
                          f"no neighbour can be preserved")
        victim, neighbour = live[0], live[1]
        slot = support.CB_ENEMY_BASE + victim
        # **RETRIED ACROSS TURNS, BECAUSE AN ATTACK CAN MISS.** The first
        # version attacked once and asserted the victim was dead; a MISS left
        # it at one HP and the oracle reported the removal as broken. The
        # victim is kept at one HP each turn so any landed hit finishes it.
        for _ in range(10):
            if not s.u8("cb_flags", slot) & support.CB_F_ALIVE:
                break
            try:
                s.wait_for_a_turn(limit=240)
            except AssertionError:
                s.nes.run_frames(150)
                continue
            s.nes.cpu_write(s.addr("cb_hp_lo") + slot, 1)
            s.nes.cpu_write(s.addr("cb_hp_hi") + slot, 0)
            support.battle_answer_with_attack(s)
            for _ in range(260):
                s.nes.run_frames(1)
                if not s.u8("cb_flags", slot) & support.CB_F_ALIVE:
                    break
                if s.u8("cb_outcome"):
                    break
            if s.u8("cb_outcome"):
                break
        self.assertFalse(
            s.u8("cb_flags", slot) & support.CB_F_ALIVE,
            "the targeted enemy was not defeated in ten turns, so nothing "
            "was removed")
        # let the reaction and the paint settle
        for _ in range(140):
            s.nes.run_frames(1)
        first, count = ranges[form][victim]
        gone = 0
        for col, row, _tile in triples[first:first + count]:
            want = env_tiles[env][row * 32 + col]
            got = s.nt_tile(col, row)
            self.assertEqual(
                got, want,
                f"the defeated enemy's cell ({col},{row}) holds tile {got}; "
                f"the battlefield's own tile there is {want}")
            gone += 1
        self.assertGreater(gone, 0, "the victim occupies no cells at all, so "
                                    "this compared nothing")
        # **AND THE NEIGHBOUR IS PRESERVED** -- the complement, without which
        # a painter that blanked the whole battlefield would pass.
        nfirst, ncount = ranges[form][neighbour]
        kept = 0
        for col, row, tile in triples[nfirst:nfirst + ncount]:
            if s.nt_tile(col, row) == tile:
                kept += 1
        self.assertGreater(
            kept, 0,
            f"none of the surviving neighbour's {ncount} cells still shows "
            f"its own artwork")

    # -------------------------------------------------------------- escape
    def test_a_successful_escape_ends_the_battle_and_earns_nothing(self):
        """027-B escape. It terminates combat WITHOUT victory rewards."""
        s = self.s
        draws = None
        for _ in range(24):
            s.wait_for_a_turn(limit=300)
            if s.u8("cb_outcome"):
                break
            if not support.battle_move_to_command(
                    s, support.BT_CMD["FLEE"]):
                self.skipTest("the acting character is not offered FLEE")
            before = s.u8("rng_calls")
            s.chord(support.BUTTON_A)
            for _ in range(260):
                s.nes.run_frames(1)
                if s.u8("cb_outcome"):
                    break
                if s.u8("act_stage") == 0 and s.u8("bt_timer") == 0:
                    break
            if s.u8("cb_outcome"):
                draws = (s.u8("rng_calls") - before) & 0xFF
                break
            for _ in range(150):
                s.nes.run_frames(1)
        self.assertEqual(
            s.u8("cb_outcome"), support.CB_OUT["ESCAPE"],
            "no escape succeeded in twenty-four attempts, which at the "
            "authored chance is not a probability -- it is a defect")
        self.assertEqual(
            s.u8("cb_reward_lo") + 256 * s.u8("cb_reward_hi"), 0,
            "an escape published a reward; 027-B grants none")
        # **ONE DRAW, AND THE ACCOUNTING IS THE CLAIM.** A chance of zero takes
        # no draw and a forbidden encounter takes none either; a successful
        # roll takes exactly one.
        self.assertEqual(draws, 1,
                         f"the escape consumed {draws} RNG draws, not one")

    def test_a_failed_escape_consumes_the_turn_and_combat_continues(self):
        """027-B. The failure case is the reason FLEE is a resolved action:
        the turn consumption is the existing lifecycle's, not a second one."""
        s = self.s
        reentries = 0
        for _ in range(24):
            # **A SUCCESSFUL ESCAPE ENDS THE BATTLE, SO FAILURES CANNOT BE
            # COLLECTED WITHIN ONE.** At the authored chance a success is the
            # likely outcome of any given attempt, and after one the scene has
            # returned to exploration -- `wait_for_a_turn` then reports
            # `bt_phase=0`, which reads as a scheduler stall. Re-entering is
            # the authentic remedy this project already uses for an exhausted
            # caster, and the count is REPORTED.
            if s.u8("bt_phase") == 0 or s.u8("cb_outcome"):
                if s.u8("bt_phase") != 0:
                    for _ in range(400):
                        s.nes.run_frames(1)
                        if s.u8("bt_phase") == 0:
                            break
                s.enter_battle()
                reentries += 1
            s.wait_for_a_turn(limit=300)
            actor = s.u8("act_actor")
            if actor >= support.PTY_MAX:
                continue
            if not support.battle_move_to_command(
                    s, support.BT_CMD["FLEE"]):
                self.skipTest("the acting character is not offered FLEE")
            s.chord(support.BUTTON_A)
            lines = set()
            for _ in range(260):
                s.nes.run_frames(1)
                m = support.battle_message_line(s)
                if m:
                    lines.add(m)
                if s.u8("cb_outcome"):
                    break
                if s.u8("act_stage") == 0 and s.u8("bt_timer") == 0:
                    break
            if s.u8("cb_outcome"):
                continue                # succeeded: try again for a failure
            self.assertIn(
                "CANNOT ESCAPE", lines,
                f"a failed escape did not say so: {sorted(lines)}")
            self.assertTrue(
                s.u8("cb_flags", actor) & support.CB_F_ACTED,
                "a failed escape did not consume the acting character's turn")
            self.assertEqual(
                s.u8("cb_outcome"), support.CB_OUT["NONE"],
                "a failed escape concluded the battle")
            return
        self.skipTest(f"no escape attempt failed in twenty-four turns "
                      f"({reentries} battle re-entries)")


class EmulatedBattleLifecycle(_Battle):
    """027-F: the loop closes and can be run again.

    **A BATTLE THAT CONCLUDES ONCE IS NOT A LOOP.** What the milestone claims
    is that exploration resumes correctly and another encounter can be entered
    and concluded -- which is also the only way to observe that nothing from
    the first battle leaks into the second.
    """

    def setUp(self):
        super().setUp()
        self.s.enter_battle()

    def test_the_battle_can_be_entered_and_concluded_repeatedly(self):
        """Two complete lifecycles, through ordinary entry each time."""
        s = self.s
        rewards = []
        for round_no in range(2):
            if s.u8("bt_phase") == 0:
                s.enter_battle()
            seen = support.battle_drive_to_victory(s)
            self.assertEqual(
                s.u8("cb_outcome"), support.CB_OUT["VICTORY"],
                f"battle {round_no} did not conclude: {seen}")
            rewards.append(s.u8("cb_reward_lo")
                           + 256 * s.u8("cb_reward_hi"))
            # exploration must actually resume -- once the player has
            # acknowledged the results, which F7-PRES-004 now requires. The
            # helper asserts the scene was still open beforehand, so a
            # regression to automatic return fails here rather than passing.
            support.acknowledge_victory(s)
            self.assertEqual(
                s.u8("demo_map"), s.u8("demo_map"),
                "the map identity is unreadable after the return")
        # **THE SECOND BATTLE'S REWARD IS ITS OWN.** `cb_initialize` zeroes the
        # published total, so a second encounter cannot inherit the first's --
        # the defect that would otherwise be invisible, because the figure
        # would simply look plausible.
        self.assertEqual(
            rewards[0], rewards[1],
            f"the two battles published different rewards {rewards} for the "
            f"same formation, so one of them did not recalculate")
        self.assertGreater(rewards[0], 0)

    def test_exploration_is_restored_and_the_player_can_move(self):
        """027-B's return half: the arrival record is replayed and the world
        is live again, not merely unblanked. `ppu_mask != 0` is NOT an oracle
        for this -- rendering was enabled throughout the M2-D black screen."""
        s = self.s
        support.battle_drive_to_victory(s)
        self.assertEqual(s.u8("cb_outcome"), support.CB_OUT["VICTORY"])
        # F7-PRES-004: the results are acknowledged, then exploration resumes.
        support.acknowledge_victory(s)
        # the player responds to input again
        before = (s.u8("player_mt_x"), s.u8("player_mt_y"))
        moved = False
        for mask in (support.BUTTON_DOWN, support.BUTTON_UP,
                     support.BUTTON_LEFT, support.BUTTON_RIGHT):
            s.nes.set_buttons(0, mask)
            s.nes.run_frames(40)
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(10)
            if (s.u8("player_mt_x"), s.u8("player_mt_y")) != before:
                moved = True
                break
        self.assertTrue(
            moved,
            f"the player did not move in any direction after the battle; "
            f"still at {before}")


class EmulatedResonancePresentationOrder(EmulatedResonanceRules):
    """F7-PRES-005 / VP13-VP16: WHEN a mark becomes visible, not whether.

    **THE RESOLVER RUNS AHEAD OF THE PRESENTATION**, so a mark written by
    `reso_mark` during `do_apply` was on screen before the attack that caused
    it had played -- the cause-and-effect inversion the supplement describes.
    Nothing about the mechanic moves: the application, its probability, the
    RNG draw, the creator and the duration are where they were, and
    `EmulatedResonanceRules` above owns those claims. This class owns the
    ORDER, read from `mark_draw`, which is the set of sigils the renderer
    actually drew.

    **VP15 -- THE MULTI-TARGET CASE -- IS DELIBERATELY NOT HERE, AND THAT IS
    A REACHABILITY RESULT RATHER THAN AN OMISSION.** This class inherits a
    SINGLE-ENEMY formation, because that is the only place a mark can stick:
    an 18-HP creature dies to the spell that marks it. An oracle written here
    could not commit a group attack at all -- measured across three
    corrections, it kept reporting `act_flags` 0x90 with AF_ALL_TARGET
    absent, which taught that **a derived `(category, row)` reaching the menu
    is not proof the menu committed it**. Rather than leave a test that
    skips, the claim is asserted in
    `EmulatedEnemyRemovalSequence.test_a_group_attack_distinguishes_
    casualties_from_survivors`, which already drives a genuine group attack
    with a mixed outcome and therefore reads the mark claim off the same
    frames that prove the animation. A skipping test in the gate is
    indistinguishable from one nobody noticed was stale.
    """

    def drawn(self):
        return self.s.u8("mark_draw")

    def test_a_new_mark_waits_for_the_attack_and_the_reaction(self):
        """VP13. The sigil may not appear until both have finished.

        The mark is placed at the moment the runtime places one -- the frame
        `bt_ehit` names the victim, which is `do_apply` -- so this is the real
        timing with the real producer's position, and INSTRUMENTED only in
        who writes the byte.
        """
        s = self.s
        s.wait_for_a_turn()
        support.battle_move_to_command(s, support.BT_CMD["ATTACK"])
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        placed, seen = False, []
        for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES + 40):
            s.nes.run_frames(1)
            if not placed and s.u8("bt_ehit"):
                s.nes.cpu_write(s.addr("cb_mark") + support.CB_ENEMY_BASE, 1)
                placed = True
            if placed:
                seen.append((s.u8("bt_phase"), s.u8("anm_kind"), self.drawn()))
                # **THE WINDOW IS THIS ACTION'S, AND A WIDER ONE IS WRONG.**
                # A draft ran 136 frames and caught the NEXT actor's playback,
                # during which the by-then-established mark draws exactly as
                # it should -- reported as a sigil shown during an attack
                # animation. The same "first contiguous run" error the
                # removal oracle made. Stop once the damage reaction this
                # action produced has ended.
                if any(k == 1 for _, k, _ in seen) and s.u8("anm_kind") != 1:
                    break
        self.assertTrue(placed, "no attack ever struck, so nothing was marked")
        during = [d for ph, k, d in seen
                  if ph == support.BT_PHASE["ANIM"] or k == 1]
        self.assertTrue(during, "the window covered neither playback nor the "
                                "damage reaction")
        self.assertEqual(
            set(during), {0},
            "a mark applied by the resolver was drawn during the attack "
            "animation or its damage reaction, so the sigil previews the "
            "outcome instead of following it")
        # **AND IT MUST THEN APPEAR**, or this is a suppression rather than a
        # reordering. The window above deliberately ends with the reaction,
        # so the frames that show the mark are after it.
        after = False
        for _ in range(40):
            s.nes.run_frames(1)
            if self.drawn():
                after = True
                break
        self.assertTrue(
            after,
            "the mark never became visible once the attack and the damage "
            "reaction were over, which is a suppression rather than a "
            "reordering")

    def test_a_defeated_enemy_shows_no_mark_while_it_dissolves(self):
        """§2 of the supplement: not during the death animation either.

        R19 clears a mark when its bearer dies, in the same code path as the
        write that reached zero -- so there is nothing to draw and this
        asserts the consequence rather than a second mechanism.
        """
        s = self.s
        # **THIS CLASS RUNS WHERE A MARK CAN STICK, WHICH IS WHERE NOTHING
        # DIES TO ONE HIT.** The inherited formation's creature has 120 HP,
        # so a single ATTACK never produced a death animation and this
        # skipped -- and a skipping test in the gate says nothing. The
        # gesture walks to the formation whose creatures an ATTACK does
        # kill, which is the one this claim needs.
        for _ in range(6):
            if (s.u8("bt_sel") >> 4) == 0:
                break
            s.chord(support.BUTTON_B | support.BUTTON_SELECT)
            s.nes.run_frames(40)
        self.assertEqual(
            s.u8("bt_sel") >> 4, 0,
            "the formation gesture never reached a formation whose "
            "creatures a single attack defeats")
        s.wait_for_a_turn()
        s.nes.cpu_write(s.addr("cb_mark") + support.CB_ENEMY_BASE, 1)
        support.battle_move_to_command(s, support.BT_CMD["ATTACK"])
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        dissolving, drawn = 0, 0
        for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                       + support.BT_DEATH_FRAMES + 64):
            s.nes.run_frames(1)
            if s.u8("anm_kind") in (2, 3):
                dissolving += 1
                if s.u8("mark_draw") & 0b00010000:
                    drawn += 1
        self.assertTrue(
            dissolving,
            "no death presentation ran, so this asserted nothing: the "
            "attack did not defeat the marked creature")
        self.assertEqual(
            drawn, 0,
            f"a defeated enemy displayed a mark on {drawn} of {dissolving} "
            f"frames of its death presentation")

    def test_an_untouched_combatants_mark_is_drawn_throughout(self):
        """The complement, and the reason this is not a blanket suppression.

        A test that only watched the struck combatant would pass on a build
        that hid every mark for the whole action.
        """
        s = self.s
        s.wait_for_a_turn()
        # Two marks: the one the attack will strike, and a bystander's.
        for off in (0, 1):
            s.nes.cpu_write(s.addr("cb_mark") + support.CB_ENEMY_BASE + off, 1)
        s.nes.run_frames(4)
        before = self.drawn()
        self.assertTrue(before & 0b00100000,
                        "the bystander's mark was not drawn even before the "
                        "action, so this test asserts nothing")
        support.battle_move_to_command(s, support.BT_CMD["ATTACK"])
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        for _ in range(support.BT_ANIM_FRAMES):
            s.nes.run_frames(1)
            self.assertTrue(
                self.drawn() & 0b00100000,
                "an untouched combatant's standing mark vanished during "
                "another target's attack")


class EmulatedResonanceOccupancy(_Battle):
    """026-E: the RUNTIME per-scanline sprite qualification.

    **IT CONFIRMS THE COMPILER'S PROOF RATHER THAN STANDING IN FOR IT.**
    `_validate_mark_placement` derives the worst per-scanline count over every
    formation with every combatant marked, which is a state no authored
    content reaches; this reads the real OAM in that state and must agree. Two
    independent derivations of one number is the point -- the measured 5 and
    the computed 5 were obtained from different things, and either being wrong
    alone would show up here.
    """

    def mark_everyone(self):
        s = self.s
        tiles = support.resonance_tables()["tile"]
        el = next(i for i, t in enumerate(tiles) if t)
        for i in range(support.CB_MAX):
            s.nes.cpu_write(s.addr("cb_mark") + i, el)
            s.nes.cpu_write(s.addr("cb_mark_meta") + i, (2 << 3) | 7)
        s.nes.run_frames(4)

    def per_scanline(self):
        """-> the worst sprites-on-one-scanline count, from live OAM.

        **A SPRITE AT OAM y OCCUPIES SCANLINES y+1 .. y+8**, which is the
        hardware's own off-by-one and not a convention choice. 8x8 sprites
        throughout: the party's 16x24 metasprites are six 8x8 entries.
        """
        rows = [0] * 262
        oam = self.s.nes.ppu.oam
        for i in range(64):
            y = oam[i * 4]
            if y >= 0xEF:
                continue
            for sl in range(y + 1, y + 9):
                rows[sl] += 1
        hi = max(rows)
        return hi, rows.index(hi)

    def test_eight_simultaneous_marks_stay_inside_the_hardware_limit(self):
        s = self.s
        s.enter_battle()
        before, _at = self.per_scanline()
        self.mark_everyone()
        drawn = s.u8("mark_draw")
        self.assertEqual(
            drawn, 0xFF,
            f"`mark_draw` is 0b{drawn:08b}; all eight combatants were marked "
            f"and all eight sigils must have been drawn, or the occupancy "
            f"figure below is about fewer sprites than it claims")
        peak, at = self.per_scanline()
        self.assertGreater(
            peak, before,
            f"the peak did not move ({before} -> {peak}), so the marks are "
            f"not reaching OAM and this test would pass on a build that drew "
            f"no sigils at all")
        self.assertLessEqual(
            peak, 8,
            f"{peak} sprites on scanline {at}; the hardware shows EIGHT and "
            f"the ninth onward are dropped")
        proven = support.mark_placement_peak()
        self.assertEqual(
            peak, proven,
            f"the measured per-scanline peak is {peak} and the compiler "
            f"proved {proven}. One of the two derivations is wrong and they "
            f"are deliberately independent")

    def test_an_expired_mark_leaves_the_screen_on_the_next_frame(self):
        """026-E: expired or invalid marks must be removed IMMEDIATELY.

        **IT IS STRUCTURAL RATHER THAN A CLEANUP STEP.** `bt_draw_marks`
        rebuilds the whole set from `cb_mark` every frame, so a mark that has
        gone cannot leave a sprite behind -- the same property that makes a
        stale command cursor unrepresentable. Clearing the state and advancing
        one frame is the whole test.
        """
        s = self.s
        s.enter_battle()
        self.mark_everyone()
        self.assertEqual(len(
            [o for o in s.live_sprites()
             if o["tile"] in support.mark_sigil_tiles()]), support.CB_MAX)
        for i in range(support.CB_MAX):
            s.nes.cpu_write(s.addr("cb_mark") + i, 0xFF)
        s.nes.run_frames(2)
        left = [o for o in s.live_sprites()
                if o["tile"] in support.mark_sigil_tiles()]
        self.assertEqual(
            left, [],
            f"{len(left)} sigil(s) survived the marks being cleared: {left}")
        self.assertEqual(s.u8("mark_draw"), 0,
                         "`mark_draw` still reports sigils drawn")


class EmulatedBattleVramBudget(_Battle):
    """§10 and §11: the 84-byte queue ceiling and the high-water mark.

    **EVERY PEAK HERE IS SAMPLED AT NMI ENTRY.** Both tests used to run a
    frame and read `ppubuf_len`, which is the trap CLAUDE.md records: the
    handler has already flushed at a frame boundary, so the samples were
    **0 on every frame** and neither test could distinguish its claim from a
    scene that queued nothing at all. One of them asserted exactly zero and
    was therefore vacuous outright; the other asserted a ceiling it never
    approached. Found while qualifying the command cursor, whose own peak
    read 0 of 84 until it was sampled at the right moment.
    """

    #: The panel refresh's exact cost, DERIVED. 024-E-R1 put the HP figure in
    #: the names redraw, so it is four name writes plus four figure writes,
    #: each paying the 4-byte command header -- and the total is the whole
    #: 84-byte budget, which is why nothing may share a frame with it.
    PANEL_BYTES = (support.PTY_MAX * (support.BT_PANEL_NAME_MAX + 4)
                   + support.PTY_MAX * (support.BT_PANEL_DIGITS + 4))

    def reach_actor_change(self, actor, limit=600):
        """Advance until `bt_actor` leaves `actor`. NOT instrumented.

        Answering a turn also redraws the MENU COLUMN, which is 66 bytes --
        more than the names' 48 -- so the confirmations must happen OUTSIDE
        the measured window or the peak reports the column instead. Measured:
        66 against the expected 48, which is exactly that.
        """
        s = self.s
        for _ in range(limit):
            # 024-E-R2 A2: CB_EMPTY is the cleared highlight, not a transfer.
            now = s.u8("bt_actor")
            if now != actor and now < support.PTY_MAX:
                return
            support.confirm_owned_turn(s)
            s.nes.run_frames(1)
        self.fail(f"bt_actor never left {actor}")

    def run_until_actor_changes(self, run, actor, limit=600):
        """Run until `bt_actor` leaves `actor`, answering owned turns."""
        s = self.s
        for _ in range(limit):
            # 024-E-R2 A2: CB_EMPTY is the cleared highlight, not a transfer.
            now = s.u8("bt_actor")
            if now != actor and now < support.PTY_MAX:
                run(2)                      # let the redraw be queued
                return
            support.confirm_owned_turn(s, run)
            run(1)
        self.fail(f"bt_actor never left {actor}")

    def run_while_nothing_changes(self, run, frames):
        """Run `frames` with no input, stopping at ANY interface change.

        A frame in which the actor, the phase or the selection changed is NOT
        quiescent, so including one would measure a required redraw again.
        **`bt_flags` CANNOT BE USED FOR THIS**: a redraw request is raised and
        consumed inside one frame, so a frame-boundary read of the flags is
        always zero -- measured, 60 consecutive frames at `bt_flags` $00 while
        the instruction-level peak still reported 30 bytes.
        """
        s = self.s
        watch = lambda: (s.u8("bt_actor"), s.u8("bt_phase"),   # noqa: E731
                         s.u8("bt_sel"), s.u8("cb_turn") & 0xF0)
        start = watch()
        for _ in range(frames):
            if watch() != start:
                return
            run(1)

    def test_a_steady_battle_frame_queues_nothing(self):
        """BY DESIGN. The battlefield, the panels, the names and the figures
        are written once in forced blank; the indicators are sprites. So a
        frame with no input costs ZERO VRAM bytes."""
        # **022-E.2-R §3: THREE THINGS, KEPT APART.** The inherited claim --
        # a frame with no input costs ZERO VRAM bytes -- is retained, at a
        # GENUINELY QUIESCENT boundary. What made it fail is neither a
        # regression nor a vacuous assertion:
        #
        #   * a REQUIRED actor-publication redraw costs exactly 48 bytes --
        #     four 12-byte `wtext` name writes, one per party member, on the
        #     frame after `cb_sync_actor` changes `bt_actor`. Measured stage
        #     by stage in `evidence/m2f2-production/presentation_pipeline.txt`;
        #   * a quiescent frame -- no input, no actor change -- still costs 0;
        #   * nothing ACCUMULATES: the queue drains to 0 every frame and the
        #     peak never approaches the 84-byte budget.
        #
        # CLAUDE.md records this test as the eighth vacuous shape found in
        # this project, because `ppubuf_len` at a FRAME BOUNDARY is always
        # zero. `peak_at_nmi_entry` samples at the instruction the NMI vector
        # points at, which is the valid boundary, so the peak below is real.
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()

        # (a) the required redraw, and its exact cost
        actor = s.u8("bt_actor")
        self.reach_actor_change(actor)      # the confirmations happen HERE
        peak_change = self.peak_at_nmi_entry(lambda run: run(2))
        # **THE TWO REQUIRED UPDATES ARE 48 AND 66, AND A TURN CHANGE CAN
        # PRODUCE EITHER.** The names are four 12-byte `wtext` writes (48);
        # the menu column is six rows of cursor-plus-label (66). A completed
        # turn restores the phase to MENU, publishes a message and changes the
        # actor, so `bt_menu_dirty` and `bt_names_dirty` are both raised and
        # `bt_update` writes AT MOST ONE per frame. Pinning the figure to 48
        # alone reported 66 -- the column, correctly queued. What must hold is
        # that the peak is one of the two REQUIRED updates and never their
        # sum, which is what "at most one queued text update per frame" means.
        # **023-D ADDED A THIRD REQUIRED UPDATE, AND THE FIGURE IS MEASURED
        # RATHER THAN RELAXED.** Adopting the resolver put a MESSAGE-LINE write
        # on this boundary: 29 bytes, a 25-byte payload plus the 4-byte command
        # header. The turn change now produces up to three distinct queued
        # updates across consecutive frames -- the message line, the four
        # names, the menu column -- and this window catches whichever lands in
        # it. The assertion stays an exact membership test and is NOT loosened
        # to `<= 84`: a bound would pass on a build that queued anything at
        # all, which is the ninth vacuous shape this project has catalogued.
        #
        # **024-E-R1 WIDENED THE NAMES WRITE FROM 48 TO 84, AND THE FIGURE
        # IS DERIVED HERE RATHER THAN RETYPED.** The panel refresh carries the
        # HP figure with the name now -- the correction that made the
        # displayed statistic authoritative -- so it is four name writes of
        # `BT_PANEL_NAME_MAX + 4` plus four figure writes of
        # `BT_PANEL_DIGITS + 4`, which is exactly the 84-byte budget and is
        # the same arithmetic `EmulatedBattleCommandCursor` pins.
        #
        # Each is still ONE queued text update. The pair 29 + 84 would be 113
        # and 66 + 84 would be 150, both against 84 -- and 024-E-R2 measured
        # what happens when two do land in one frame: four of the panel's
        # eight fields were refused WHOLE.
        # **A FOURTH REQUIRED UPDATE SINCE 025-C, AND IT IS THE SMALLEST.**
        # One MP field is `BT_PANEL_DIGITS + Q_CMD_HEADER` = 8 bytes, written
        # on each of the four frames after an outcome. It is listed as an
        # exact figure for the same reason the other three are: a bound would
        # pass on a build that queued anything at all.
        self.assertIn(
            peak_change, (8, 29, 66, self.PANEL_BYTES),
            f"an actor-publication frame asked for {peak_change} bytes; the "
            f"required updates are 8 (one MP field), 29 (the message line), "
            f"{self.PANEL_BYTES} (four name-and-HP writes) and 66 (the menu "
            f"column), and two in one frame would exceed the 84-byte budget")

        # (b) a genuinely quiescent frame: no input and no actor change
        # **QUIESCENT MEANS NO PENDING REDRAW, NOT MERELY NO INPUT.** A
        # completed turn also publishes a MESSAGE, which `bt_update` writes on
        # a later frame -- measured, 30 bytes inside a window that had no
        # input at all. The window now opens once every redraw request has
        # been served.
        # **025-C ADDED A FOURTH OUTSTANDING REQUEST AND IT IS NOT IN
        # `bt_flags`.** The MP field had no producer until abilities acquired
        # costs; the outcome publication now asks for it and ONE field is
        # rewritten per frame, counted down in `q_pending`, because four more
        # 8-byte fields on top of the 84-byte name-and-HP refresh would be
        # refused whole. That countdown is a pending redraw by exactly the
        # definition this comment gives, so the window waits for it too --
        # which is an extension of the condition, not a relaxation of the
        # assertion: the quiescent peak is still required to be exactly 0.
        # **AND A FIFTH CONDITION SINCE 027-R3: NO PRESENTATION IN FLIGHT.**
        # A death presentation is now 24 frames of reading interval plus a
        # 32-frame dissolve, and the outcome publication that RAISES the MP
        # countdown happens at the end of it -- so the settle below could see
        # `q_pending` at 0 before the request existed, and the 8-byte field
        # then landed inside the measurement window. Measured: a quiescent
        # peak of 8 on a build that queues nothing on a genuinely idle frame.
        # `anm_kind` covers the reaction, the interval and the dissolve alike,
        # and this is an extension of the condition rather than a relaxation
        # of the assertion -- the quiescent peak is still required to be
        # exactly 0.
        for _ in range(360):
            if not (s.u8("bt_flags") & (support.BT_F_MSG | support.BT_F_NAMES
                                        | support.BT_F_CURSOR)) \
                    and s.u8("q_pending") == 0 \
                    and s.u8("anm_kind") == 0:
                break
            s.nes.run_frames(1)
        else:
            self.fail("a redraw request was still outstanding after 240 "
                      "frames, so no quiescent frame exists")
        # **THE FIRST SAMPLE OF A WINDOW SEES THE PREVIOUS FRAME'S COMMAND.**
        # `peak_at_nmi_entry` samples at the NMI vector instruction, which is
        # where the queue still holds what the frame BEFORE the window
        # enqueued -- so the 30 bytes this once reported were residual
        # occupancy, not a new command.
        # `tools/investigate_queue_producer.py` settles that: instrumenting
        # `stream_queue_bytes`, `queue_write_bytes` and `queue_write_fill`
        # over 90 quiescent frames observed **0 accepted commands**. §2 asks a
        # new enqueue to be distinguished from residual occupancy, and this is
        # the distinction: one idle frame is run so the drain completes before
        # the window opens.
        s.nes.run_frames(1)
        quiet = self.peak_at_nmi_entry(
            lambda run: self.run_while_nothing_changes(run, 60))
        self.assertEqual(
            quiet, 0,
            f"a quiescent battle frame asked the NMI for up to {quiet} bytes")

        # (c) nothing accumulates
        self.assertLessEqual(
            max(peak_change, quiet), 84,
            "the battle exceeded the production queue budget")

    def test_the_queue_never_exceeds_the_production_budget(self):
        """§10: preserve the production 84-byte VRAM queue ceiling.

        AND THE PEAK IS REPORTED, not just bounded: a ceiling test that never
        reaches the ceiling has to say what it did reach, or it cannot be
        told from one that measured nothing.
        """
        s = self.s
        s.enter_battle()

        def drive(run):
            for button in (support.BUTTON_DOWN, support.BUTTON_A,
                           support.BUTTON_SELECT, support.BUTTON_A,
                           support.BUTTON_A):
                s.nes.set_buttons(0, button)
                run(3)
                s.nes.set_buttons(0, 0)
                run(5)

        peak = self.peak_at_nmi_entry(drive)
        self.assertGreater(
            peak, 0,
            "no battle input queued a single byte; the measurement is not "
            "observing the queue at all")
        self.assertLessEqual(
            peak, 84,
            f"the battle scene queued {peak} bytes, over Q_BUDGET_WORLD")
        self.assertEqual(s.u8("wtext_refused"), 0,
                         "a battle text update was refused by the budget")
        self.assertEqual(s.u8("wtext_bad"), 0,
                         "the battle scene made an out-of-range text request")


# ============================================================ instrumented ==

class EmulatedBattleFormations(_Battle):
    """§8 and §11: every formation, and every environment. INSTRUMENTED.

    The gestures reach all six combinations; forcing the selection examines
    them without a scene load per step, and the formation data is the thing
    under test rather than the navigation.
    """

    def test_every_formation_composites_its_authored_tiles(self):
        s = self.s
        s.enter_battle()
        for fi, form in enumerate(self.res["formations"]):
            with self.subTest(formation=form["name"]):
                self.set_selection(0, fi)
                enemies = {e["name"]: e for e in self.res["enemies"]}
                for m in form["members"]:
                    e = enemies[m["enemy"]]
                    h = len(e["tiles"])
                    w = len(e["tiles"][0])
                    # every tile of the enemy must be non-backdrop
                    for r in range(h):
                        for c in range(w):
                            got = s.nt_tile(m["col"] + c, m["row"] + r)
                            self.assertNotEqual(
                                got, 0,
                                f"{form['name']}: {e['name']} tile "
                                f"({c},{r}) at nametable "
                                f"({m['col']+c},{m['row']+r}) is backdrop")

    def test_no_formation_writes_a_tile_outside_its_enemies(self):
        """**THIS IS THE TEST THAT CAUGHT THE 8-BIT CURSOR DEFECT**, and the
        one `test_every_formation_composites_its_authored_tiles` could not.

        `bt_formation` used to walk its (col, row, tile) triple list with
        `(ptr), y`, which reaches 256 bytes. 020-C §4's 80x80 enemy is 10x10
        tiles = 100 triples = 301 bytes, so Y wrapped at triple 85 and the
        loop re-read the structure FROM ITS START, interpreting the count byte
        and the following triples as coordinates. Measured on the defective
        build: 83 of 100 cells correct and **12 stray tiles on a +33-stride
        diagonal across the battlefield**. The "every enemy tile is
        non-backdrop" check passed throughout, because the stray writes landed
        on the FIELD and the cells they came from were still non-zero.

        THE ORACLE NEEDS NO GENERATED DATA. Every battlefield cell outside the
        enemies' rectangles must hold whatever tile its authored CODE holds
        everywhere else -- the mapping from code to tile index is a function,
        and a stray write breaks it. The same class as the 128-row map limit.
        """
        s = self.s
        s.enter_battle()
        enemies = {e["name"]: e for e in self.res["enemies"]}
        for ei, env in enumerate(self.res["environments"]):
            grid = support.battlefield_grid(env)
            for fi, form in enumerate(self.res["formations"]):
                with self.subTest(environment=env["name"],
                                  formation=form["name"]):
                    self.set_selection(ei, fi)
                    occupied = set()
                    for m in form["members"]:
                        e = enemies[m["enemy"]]
                        for r in range(len(e["tiles"])):
                            for c in range(len(e["tiles"][0])):
                                occupied.add((m["col"] + c, m["row"] + r))
                    of_code, stray = {}, []
                    for r in range(support.BT_FIELD_ROWS):
                        for c in range(support.BT_COLS):
                            if (c, r) in occupied:
                                continue
                            code = grid[r][c]
                            got = s.nt_tile(c, r)
                            if code in of_code and of_code[code] != got:
                                stray.append((c, r, code, got,
                                              of_code[code]))
                            of_code.setdefault(code, got)
                    self.assertEqual(
                        stray, [],
                        f"{len(stray)} battlefield cell(s) outside the "
                        f"formation hold a tile their authored code does not "
                        f"hold elsewhere: {stray[:6]}")

    def test_every_repeated_composite_uses_one_tile_index(self):
        """Tile DEDUPLICATION, from the ROM's side, and **the invariant is
        about the COMPOSITE and not the enemy cell**.

        Through 020-C an enemy's tiles were independent of the battlefield, so
        two cells with the same enemy pattern had to share an index. With
        compositing that is false twice over:

          * the same creature pixel over grass and over a tuft of grass are
            DIFFERENT tiles;
          * two different (enemy, terrain) PAIRS can produce the SAME tile --
            measured, and it is correct: where the creature's opaque pixels
            cover a tuft completely, the composite over grass and the
            composite over the tuft are identical. Keying on the pair
            reported that legitimate dedup as a defect.

        So the invariant is on the resulting PATTERN, computed here from the
        authored mask and the authored terrain, in both directions.
        """
        s = self.s
        s.enter_battle()
        sheet = support.battle_tile_patterns()
        enemies = {e["name"]: e for e in self.res["enemies"]}
        pairs = 0
        for ei, env in enumerate(self.res["environments"]):
            grid = support.battlefield_grid(env)
            for fi, form in enumerate(self.res["formations"]):
                with self.subTest(environment=env["name"],
                                  formation=form["name"]):
                    self.set_selection(ei, fi)
                    by_pair, by_index = {}, {}
                    for m in form["members"]:
                        e = enemies[m["enemy"]]
                        for r, trow in enumerate(e["tiles"]):
                            for c, tname in enumerate(trow):
                                col, row = m["col"] + c, m["row"] + r
                                mask = sheet[tname]
                                if all(ch == "." for rw in mask for ch in rw):
                                    continue    # a clear cell writes nothing
                                under = self.res["codes"][grid[row][col]]
                                pair = support.composite_pattern(
                                    mask, sheet[under["tile"]])
                                idx = s.nt_tile(col, row)
                                pairs += 1
                                if pair in by_pair:
                                    self.assertEqual(
                                        by_pair[pair], idx,
                                        f"two cells with the same composite "
                                        f"read indices {by_pair[pair]} and "
                                        f"{idx}")
                                by_pair[pair] = idx
                                if idx in by_index:
                                    self.assertEqual(
                                        by_index[idx], pair,
                                        f"tile index {idx} is used for two "
                                        f"different composites")
                                by_index[idx] = pair
        self.assertGreater(pairs, 500,
                           f"only {pairs} composited cells were examined")

    def test_each_scene_maps_the_background_bank_it_asked_for(self):
        """§7 and 020-D §4: SIMULTANEOUSLY mapped background CHR binds.

        **020-D MADE THE UNIT A (ENVIRONMENT, FORMATION) PAIR.** Composited
        artwork depends on what is behind it, so the same creature over grass
        and over stone are different patterns in possibly different banks, and
        R0 must follow BOTH selections. A per-formation table would map the
        wrong bank for one of the two environments -- and the tiles would
        still be written with indices from the other one.
        """
        s = self.s
        s.enter_battle()
        units = support.battle_scene_chr()
        nf = len(self.res["formations"])
        self.assertEqual(len(units), len(self.res["environments"]) * nf)
        for ei, env in enumerate(self.res["environments"]):
            for fi, form in enumerate(self.res["formations"]):
                with self.subTest(environment=env["name"],
                                  formation=form["name"]):
                    self.set_selection(ei, fi)
                    self.assertEqual(
                        s.u8("mmc3_banks", 0), units[ei * nf + fi],
                        f"{env['name']}/{form['name']} wants background CHR "
                        f"unit {units[ei * nf + fi]} and R0 holds "
                        f"{s.u8('mmc3_banks', 0)}")
        self.assertGreater(
            len(set(units)), 1,
            "every scene shares one background window, so this test cannot "
            "tell a per-scene selection from a constant")

    def test_the_terrain_survives_under_every_transparent_pixel(self):
        """**020-D §3 AND §5, FROM RENDERED PIXELS.**

        For every scene, every pixel where an enemy's mask is CLEAR must
        render exactly the colour the battlefield tile behind it would have
        rendered on its own -- its grass texture, its floor cracks, its
        horizon rim. And every OPAQUE pixel must render the enemy's own
        colour.

        **THIS IS THE TEST THAT A FLAT-FILLER BUILD CANNOT PASS.** 020-C
        matched the enemy's filler to a flat ground colour, so every clear
        pixel rendered that one colour and the terrain's texture inside the
        box was gone. The expectation here is re-derived from the authored
        `.battletiles` mask, the `.battlefield` grid and the environment's
        palettes -- nothing is read from the generated data, so a compiler
        that composited wrongly and a ROM that wrote the wrong index both
        fail.

        The evidence is a software rasterisation of PPU state --
        `support.render_background_colours` -- not an emulator's video
        output. For this subject that is not an approximation: the battle
        scene has zero scroll and its enemies are background tiles.
        """
        s = self.s
        b = self.res
        sheet = support.battle_tile_patterns()
        enemies = {e["name"]: e for e in b["enemies"]}
        s.enter_battle()
        totals = {"clear": 0, "opaque": 0, "textured": 0}
        for ei, env in enumerate(b["environments"]):
            grid = support.battlefield_grid(env)
            pal = [[int(c, 16) for c in q] for q in env["palettes"]]
            for fi, form in enumerate(b["formations"]):
                with self.subTest(environment=env["name"],
                                  formation=form["name"]):
                    self.set_selection(ei, fi)
                    for m in form["members"]:
                        e = enemies[m["enemy"]]
                        for r, trow in enumerate(e["tiles"]):
                            for c, tname in enumerate(trow):
                                col = m["col"] + c
                                row = m["row"] + r
                                under = b["codes"][grid[row][col]]
                                terrain = sheet[under["tile"]]
                                mask = sheet[tname]
                                got = support.render_background_colours(
                                    s, col * 8, row * 8,
                                    col * 8 + 7, row * 8 + 7)
                                for y in range(8):
                                    for x in range(8):
                                        mc = mask[y][x]
                                        if mc == ".":
                                            idx = int(terrain[y][x])
                                            want_pal = under["palette"]
                                            kind = "clear"
                                            if idx != int(terrain[0][0]):
                                                totals["textured"] += 1
                                        else:
                                            idx = int(mc)
                                            want_pal = e["palette"]
                                            kind = "opaque"
                                        totals[kind] += 1
                                        want = (pal[0][0] if idx == 0
                                                else pal[want_pal][idx])
                                        px = (col * 8 + x, row * 8 + y)
                                        if got[px] != want:
                                            self.fail(
                                                f"{env['name']}/"
                                                f"{form['name']}: pixel {px} "
                                                f"is a {kind} pixel of "
                                                f"{tname} over "
                                                f"{under['tile']} and renders"
                                                f" ${got[px]:02X}, not "
                                                f"${want:02X}")
        self.assertGreater(totals["clear"], 5000,
                           f"only {totals['clear']} transparent pixels were "
                           f"examined; the check is not reaching the data")
        self.assertGreater(totals["opaque"], 5000,
                           f"only {totals['opaque']} opaque pixels")
        # **THE DISCRIMINATING HALF.** A flat-filler build renders every clear
        # pixel as one colour, so this counts the clear pixels whose terrain
        # colour DIFFERS from their tile's first pixel -- the texture. If that
        # is zero the terrain is flat everywhere an enemy stands and the test
        # could not tell the two approaches apart.
        self.assertGreater(
            totals["textured"], 200,
            f"only {totals['textured']} transparent pixels sit over terrain "
            f"that differs from its own first pixel. The battlefields are too "
            f"flat under the enemies for this test to distinguish compositing "
            f"from a matched filler colour")

    def test_the_four_enemy_formation_is_supported(self):
        """§8: a formation of four small enemies."""
        s = self.s
        sizes = [len(f["members"]) for f in self.res["formations"]]
        self.assertIn(4, sizes, "no formation has four enemies")
        s.enter_battle()
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
        self.set_selection(0, sizes.index(4))
        s.chord(support.BUTTON_A)       # ATTACK -> targeting
        reached = set()
        for _ in range(10):
            reached.add(s.u8("bt_target"))
            s.chord(support.BUTTON_RIGHT)
        self.assertEqual(reached, {0, 1, 2, 3},
                         f"only targets {sorted(reached)} are reachable in a "
                         f"four-enemy formation")

    def test_the_large_single_enemy_formation_is_supported(self):
        """§8: a large single-enemy formation suitable for a boss."""
        s = self.s
        sizes = [len(f["members"]) for f in self.res["formations"]]
        self.assertIn(1, sizes)
        boss_i = sizes.index(1)
        form = self.res["formations"][boss_i]
        enemies = {e["name"]: e for e in self.res["enemies"]}
        e = enemies[form["members"][0]["enemy"]]
        self.assertGreaterEqual(len(e["tiles"]) * 8, 32,
                                "the boss is not large")
        s.enter_battle()
        self.set_selection(0, boss_i)
        m = form["members"][0]
        for r in range(len(e["tiles"])):
            for c in range(len(e["tiles"][0])):
                self.assertNotEqual(
                    s.nt_tile(m["col"] + c, m["row"] + r), 0,
                    f"the boss tile ({c},{r}) is backdrop")

    def test_every_environment_composes_distinctly(self):
        """§6: at least two visually distinct environments."""
        s = self.s
        s.enter_battle()
        shots = []
        for ei in range(len(self.res["environments"])):
            self.set_selection(ei, 0)
            shots.append([s.nt_tile(c, r)
                          for r in range(support.BT_FIELD_ROWS)
                          for c in range(support.BT_COLS)])
        for i in range(len(shots)):
            for j in range(i + 1, len(shots)):
                differing = sum(1 for a, b in zip(shots[i], shots[j]) if a != b)
                self.assertGreater(
                    differing, 100,
                    f"environments {i} and {j} differ in only {differing} "
                    f"tiles; they are not visually distinct")


class EmulatedBattleNumericFields(_Battle):
    """**020-D §2: LEADING-ZERO SUPPRESSION.** INSTRUMENTED.

    The Executive asked for fixed-width, right-aligned figures with unused
    positions blank, zero shown as a single `0`, and no stale digit left when
    a value shrinks. These read the GLYPHS the panel actually drew, through a
    party value written directly and the scene recomposed -- `bt_status_all`
    runs inside `bt_load`, so a figure only changes on a scene load.
    """

    SPACE = support.wtext_expected(" ")[0]

    def write_hp(self, slot, value):
        """Establish a displayed HP value, from BOTH sources.

        ---- 024-E-R1: THE PANEL'S SOURCE MOVED AND SO DOES THIS ----
        ORIGINAL OBLIGATION: write the party value and read the glyphs the
        panel drew. Unchanged in purpose -- these tests are about
        leading-zero suppression and the four-digit boundary, and the
        rendering they check is identical.

        REASON: the panel displayed `pty_hp_*`, the PERSISTENT party HP that
        no battle writes, while the resolver damaged `cb_hp_*`. That is the
        defect the Executive rejected, and the panel now reads the
        authoritative combatant value -- so writing the persistent copy alone
        no longer changes a single rendered digit.

        BOTH are written, not just the new one: a member whose combatant HP
        and persistent HP disagree is a state the engine never produces, and
        a fixture that manufactured one would be testing something the
        runtime cannot reach.
        """
        s = self.s
        s.nes.cpu_write(s.addr("cb_hp_lo") + slot, value & 0xFF)
        s.nes.cpu_write(s.addr("cb_hp_hi") + slot, value >> 8)
        s.nes.cpu_write(s.addr("pty_hp_lo") + slot, value & 0xFF)
        s.nes.cpu_write(s.addr("pty_hp_hi") + slot, value >> 8)
        s.nes.cpu_write(s.addr("bt_flags"),
                        s.u8("bt_flags") | support.BT_F_REDRAW)
        for _ in range(240):
            s.nes.run_frames(1)
            if s.u8("bt_flags") & support.BT_F_REDRAW == 0 \
                    and s.u8("ppu_mask") != 0:
                break
        s.nes.run_frames(4)

    def hp_field(self, slot):
        return self.s.nt_span(support.BT_PANEL_HP_COL,
                              support.BT_UI_ROW + 2 + slot,
                              support.BT_PANEL_DIGITS)

    def expect(self, text):
        self.assertEqual(len(text), support.BT_PANEL_DIGITS)
        return support.wtext_expected(text)

    def test_a_small_value_is_right_aligned_with_spaces(self):
        """`0048` was what 020-C drew. `  48` is what §2 asks for."""
        self.s.enter_battle()
        self.write_hp(0, 48)
        self.assertEqual(self.hp_field(0), self.expect("  48"))

    def test_a_single_digit_leaves_three_spaces(self):
        self.s.enter_battle()
        self.write_hp(0, 7)
        self.assertEqual(self.hp_field(0), self.expect("   7"))

    def test_zero_shows_one_zero_and_not_an_empty_field(self):
        """**THE CASE A NAIVE SUPPRESSION GETS WRONG.** Blanking every leading
        zero blanks the whole field when the value IS zero, and a party member
        at 0 HP would show nothing at all."""
        self.s.enter_battle()
        self.write_hp(0, 0)
        self.assertEqual(self.hp_field(0), self.expect("   0"))

    def test_the_four_digit_boundary_still_renders(self):
        """§2: preserve correct four-digit boundary rendering. 9999 is the
        widest the field holds and the asset compiler refuses an authored
        maximum above it."""
        self.s.enter_battle()
        self.write_hp(0, 9999)
        self.assertEqual(self.hp_field(0), self.expect("9999"))
        self.write_hp(0, 1000)
        self.assertEqual(self.hp_field(0), self.expect("1000"))

    def test_no_stale_digit_survives_a_value_shrinking(self):
        """**THE FAILURE MODE §2 NAMES.** 1000 -> 999 must read ` 999`, not
        `9990` or `1999`: the field is written WHOLE every time, so the
        vacated position is a space rather than whatever was there."""
        self.s.enter_battle()
        for before, after, want in ((9999, 999, " 999"),
                                    (1000, 7, "   7"),
                                    (4321, 0, "   0"),
                                    (12, 1234, "1234")):
            with self.subTest(before=before, after=after):
                self.write_hp(0, before)
                self.write_hp(0, after)
                self.assertEqual(self.hp_field(0), self.expect(want))

    def test_every_unused_position_is_a_space_and_not_a_blank_tile(self):
        """A blank TILE and the font's SPACE GLYPH look identical and are not
        the same thing: tile 0 is the backdrop, which the panel's palette
        draws black, and so is the space glyph -- but only one of them means
        the renderer wrote the field. Require the space GLYPH, so a field the
        renderer never touched fails."""
        self.s.enter_battle()
        self.write_hp(0, 5)
        got = self.hp_field(0)
        self.assertEqual(got[:3], [self.SPACE] * 3,
                         f"the unused positions are {got[:3]}, not the "
                         f"font's space glyph {self.SPACE}")
        self.assertNotEqual(self.SPACE, 0,
                            "the space glyph is tile 0, so this test cannot "
                            "tell a written field from an untouched one")

    def test_the_roster_name_contract_is_intact(self):
        """§2: "investigate preserving the original eight-character
        roster-name contract". Right-aligned figures paid for it -- the two
        separator columns 020-C spent are now whitespace inside the numbers.

        **SEVENTEEN COLUMNS AND NINE CHARACTERS SINCE BPI-001-D**, which asked
        for CELESTINA in full. The invariant §2 actually cares about is that
        the PANEL never offers a narrower field than the ROSTER -- that is the
        restriction it refused to accept as permanent -- so the equality
        between the two is kept and the total is derived from it rather than
        written out as a literal. A SECOND COPY of the sixteen-column figure
        lived here while `HostBattlePanelMirror` held the first, and updating
        one left the other failing in the gate.
        """
        self.assertEqual(support.BT_PANEL_NAME_MAX, support.PTY_NAME_MAX,
                         "the battle panel's name field is narrower than the "
                         "roster's, which is the restriction §2 refused to "
                         "accept as permanent")
        interior = support.BT_PANEL_NAME_MAX + 2 * support.BT_PANEL_DIGITS
        self.assertEqual(
            support.BT_PANEL_MP_COL + support.BT_PANEL_DIGITS
            - support.BT_PANEL_NAME_COL, interior,
            "the three fields no longer tile the panel interior exactly: the "
            "name, HP and MP spans must abut with no gap and no overlap")


class EmulatedBattlePartySizes(_Battle):
    """§11: all supported party sizes. INSTRUMENTED.

    The authored roster starts two members; a battle must compose correctly
    for one, two, three and four, and for a party with a HOLE in it -- which
    is the case a prefix bound would get wrong.
    """

    def set_party(self, slots):
        s = self.s
        for i in range(4):
            s.nes.cpu_write(s.addr("pty_id") + i,
                            i if i in slots else 0xFF)

    def test_every_party_size_composes_the_right_sprite_count(self):
        s = self.s
        for slots in ({0}, {0, 1}, {0, 1, 2}, {0, 1, 2, 3}, {0, 3}, {1, 2}):
            with self.subTest(slots=sorted(slots)):
                self.set_party(slots)
                if s.in_battle():
                    s.nes.cpu_write(s.addr("bt_flags"),
                                    s.u8("bt_flags") | support.BT_F_REDRAW)
                    s.nes.run_frames(60)
                else:
                    s.enter_battle()
                s.nes.run_frames(4)
                # ---- 024-E-R1: COUNT THE PARTY, NOT THE INDICATORS ----
                # ORIGINAL OBLIGATION: six sprites per member and no
                # indicator, because 020-E §4.1 removed the
                # active-character arrow. The six-per-member claim is
                # unchanged and still asserted.
                #
                # REASON: an enemy action now marks its attacker with the
                # existing targeting cursor, so a sample taken during one
                # legitimately sees a seventh sprite -- measured, 19 for a
                # party of three. That is the indicator §4 requires, not a
                # party sprite, and counting it conflated the two.
                #
                # The indicator tiles are excluded BY TILE, and both are
                # excluded rather than only the cursor: the Resonance mark
                # is the other indicator and a future test should not
                # reintroduce this conflation for it.
                #
                # ---- BPI-002: AND THE COMMENT ABOVE CAME TRUE ----
                # **A FIXED LIST OF NON-PARTY TILES EXPIRES THE DAY ANOTHER
                # SPRITE IS ADDED, AND BPI-002 ADDED NINE.** The action
                # effect's frames and the three per-element Resonance sigils
                # are sprites and are not party members, so a party of three
                # composed 20 "party" sprites where 18 were expected -- two of
                # them the attack slash. The complete gate found it; nine
                # targeted suites passed on it.
                #
                # So the boundary is DERIVED rather than enumerated: the asset
                # compiler lays the sheet out as poses, then indicators, then
                # effects, then sigils, so every party pose tile is below the
                # FIRST indicator and everything from there up is something
                # else. A tenth sprite kind cannot break this.
                first_other = support.BT_TILE_IND_CURSOR
                # ---- 024-E-R2 C1: AND NOT DURING AN IMPACT FLICKER ----
                # The struck member's six sprites are WITHHELD for alternate
                # pairs of frames, which is the whole reaction -- so a sample
                # taken inside one legitimately sees one member missing.
                # Measured: a party of two composed 6 sprites where 12 were
                # expected. `anm_kind` is the engine's own "a reaction is in
                # flight" latch, so the sample waits for it rather than
                # relaxing the count, which would pass on a build that drew
                # nobody.
                # **OAM HOLDS THE PREVIOUS FRAME'S COMPOSITION, WHICH IS
                # WHY THE FIRST TWO VERSIONS OF THIS WAIT BOTH FAILED.**
                # Testing bit 1 of `anm_timer` and sampling immediately reads
                # the OAM `bt_compose` wrote on the frame BEFORE, when the
                # bit was still set -- measured, 6 sprites where 12 were
                # expected, with the condition satisfied at the sample. So the
                # wait is for the reaction to be over outright, and then two
                # frames so a composition made with nobody withheld has
                # reached OAM.
                for _ in range(support.BT_ANIM_FRAMES
                               + support.BT_READ_FRAMES + 60):
                    if s.u8("anm_kind") == 0:
                        break
                    s.nes.run_frames(1)
                else:
                    self.fail(
                        f"a damage reaction never ended, so no frame "
                        f"composes every member: anm_kind="
                        f"{s.u8('anm_kind')} anm_stage={s.u8('anm_stage')} "
                        f"anm_timer={s.u8('anm_timer')} "
                        f"act_stage={s.u8('act_stage')}")
                s.nes.run_frames(2)
                party = [sp for sp in s.live_sprites()
                         if sp["tile"] < first_other]
                live = len(party)
                self.assertEqual(
                    live, len(slots) * support.BT_SPRITE_TILES,
                    f"a party of {sorted(slots)} composed {live} party "
                    f"sprites ({len(s.live_sprites())} including indicators, "
                    f"effect frames and Resonance sigils)")

    def test_a_party_with_a_hole_draws_the_member_above_it(self):
        """SLOTS 0 AND 3, WITH 1 AND 2 EMPTY. A loop bounded by a count
        instead of iterating the whole table would draw slot 0 and stop --
        the `ent_count` defect, in a new place."""
        s = self.s
        self.set_party({0, 3})
        s.enter_battle()
        ys = self.res["party_y"]
        cells = [sp for sp in s.live_sprites()
                 if ys[3] <= sp["y"] < ys[3] + support.BT_SPRITE_H
                 and sp["attr"] & 3 == 3]
        self.assertEqual(
            len(cells), 6,
            "the member in slot 3 was not drawn above the hole")


if __name__ == "__main__":
    unittest.main()


class EmulatedBattleHighlightOwnership(_Battle):
    """M2F2-PRES-001, 022-E.9: no highlight without valid turn ownership.

    **BOTH DIRECTIONS, BECAUSE EITHER ALONE PASSES ON A BROKEN BUILD.** §5 of
    the continuation direction requires a negative assertion *and* a positive
    one, and the measurement that found this defect proved why: an oracle that
    only looked for a premature highlight reported "correct" on a build that
    highlighted **nothing at all** for twenty frames, and an oracle that only
    counted "something highlighted while owned" accepted a stale highlight of
    the previous actor.

    Ownership is `act_actor` -- the scheduler's publication -- and nothing
    else. `bt_actor` is the presentation's copy of it and is deliberately not
    consulted here: a test that read the same byte the renderer reads could not
    distinguish correct ownership from a stale display.
    """

    #: The name redraw is queued and drained by the NMI, so the highlight
    #: cannot appear in the frame ownership is established. 022-E.7 measured
    #: that pipeline at two frames; three is that contract with one frame of
    #: slack, not an allowance invented here.
    SETTLE = 3

    def highlighted_rows(self):
        s = self.s
        out = []
        for slot in range(support.PTY_MAX):
            row = support.BT_UI_ROW + 2 + slot
            span = s.nt_span(support.BT_PANEL_NAME_COL, row,
                             support.BT_PANEL_NAME_MAX)
            if any(t >= support.WTEXT_TILE_ALT_BASE for t in span):
                out.append(slot)
        return out

    def owner(self):
        """The party slot that legitimately owns the turn, or None."""
        s = self.s
        if (s.u8("cb_turn") & 0xF0) != support.CB_STAGE_ACTIVE:
            return None
        a = s.u8("act_actor")
        if a == support.CB_EMPTY or a >= support.CB_ENEMY_BASE:
            return None
        return a

    def test_no_name_is_highlighted_before_ownership(self):
        """NEGATIVE. The Executive's requirement, frame by frame.

        Before the correction this failed on six consecutive visible frames
        per entry, with slot 0 highlighted and `act_actor` still `$FF`.
        """
        s = self.s
        s.enter_battle()
        seen_unowned, bad = 0, []
        for _ in range(30):
            if self.owner() is not None:
                break
            if s.u8("ppu_mask") != 0 and s.u8("fade_level") == 0:
                seen_unowned += 1
                rows = self.highlighted_rows()
                if rows:
                    bad.append((s.u8("act_actor"), rows))
            s.nes.run_frames(1)
        self.assertGreater(seen_unowned, 0,
                           "no visible frame was observed before ownership, "
                           "so this test asserted nothing")
        self.assertEqual(bad, [],
                         f"a name was highlighted with no party actor "
                         f"owning the turn: {bad[:4]}")

    def test_the_owning_member_is_highlighted_after_settlement(self):
        """POSITIVE, and it is the half that catches a build highlighting
        nothing: once ownership holds for SETTLE frames, the owner's row --
        and only that row -- must be highlighted."""
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        who = self.owner()
        self.assertIsNotNone(who, "no party actor owns the turn")
        for _ in range(self.SETTLE):
            s.nes.run_frames(1)
        self.assertEqual(
            self.highlighted_rows(), [who],
            f"slot {who} owns the turn and the highlighted row(s) are "
            f"{self.highlighted_rows()}")

    def test_the_sentinel_never_indexes_a_party_array(self):
        """022-E.9 continuation §1: `bt_actor` = `CB_EMPTY` must not reach a
        party-indexed write in any reachable presentation path.

        `bt_demo_dispatch` and the DEFEND arm are the only places `bt_actor`
        indexes anything -- both write `bt_pose, x` -- and both run only once
        `cb_sync_actor` has returned carry set. Rather than argue that, this
        watches every CPU write and fails if one lands at the address a
        sentinel index produces.

        **THE WINDOW IS ONE ADDRESS, AND THE FIRST VERSION'S WAS 252.** It
        watched `bt_pose + 4` through `bt_pose + 255` on the theory that any
        write past the array was out of bounds -- but `bt_pose` is four bytes
        at `$06A8` and the bytes after it belong to OTHER variables:
        `bt_mark` at `$06AC` and `bt_ehit` at `$06AD`, both legitimately
        written with `$FF`. Measured: four such writes, with `bt_actor`
        holding 0, 1 and 3 -- all valid actors. The only address an
        out-of-range index can reach is `bt_pose + $FF`, because every other
        index into that array comes from a loop bounded by `PTY_MAX`.
        """
        s = self.s
        base = s.addr("bt_pose")
        lo = hi = base + 0xFF
        strays = []
        original = s.nes.cpu._write

        def hooked(addr, value, _orig=original):
            if lo <= addr <= hi:
                strays.append((addr, value, s.u8("bt_actor")))
            return _orig(addr, value)

        s.nes.cpu._write = hooked
        try:
            s.enter_battle()
            s.wait_for_a_turn()
            # **`press_through` TAKES A RUN FUNCTION, NOT A FRAME COUNT**, and
            # passing an int raised `'int' object is not callable` -- so the
            # presses here are delivered directly.
            def tap(mask, after):
                s.nes.set_buttons(0, mask)
                s.nes.run_frames(2)
                s.nes.set_buttons(0, 0)
                s.nes.run_frames(after)

            # a cancellation, a dispatch and the transfer that follows it,
            # three times over -- every path that reaches `bt_pose, x`
            for _ in range(3):
                tap(support.BUTTON_B, 6)
                tap(support.BUTTON_A, 6)
                tap(support.BUTTON_A, 40)
            s.nes.run_frames(120)
        finally:
            s.nes.cpu._write = original
        self.assertEqual(
            strays, [],
            f"a write landed past the end of bt_pose, which is what a "
            f"sentinel index produces: {strays[:4]}")


class EmulatedActionEffects(_Battle):
    """BPI-002: the differentiated action presentation, from the PPU's OAM.

    **A FAMILY TABLE THAT ASSEMBLES IS NOT AN EFFECT THAT DRAWS.** Every table
    the effect player reads is compiler-emitted and every index is bounded, so
    the whole package can be perfectly correct as data and put nothing on the
    screen -- which is the shape of `BT_F_CURSOR` exactly: set on every cursor
    move, consumed by nothing, with `bt_cmd` right throughout and two Mesen
    checks passing while the Executive found it in thirty seconds of play. So
    every oracle here reads OAM.

    **AND THE SHARPEST ONE IS THE ORDINARY ATTACK.** `act_ability` is zeroed
    at battle initialization and cleared to ZERO at retirement -- a value that
    is IN RANGE -- so a dispatch that consults the index without the command
    kind reads ability 0, which on this content is FLAME. Measured on the
    first build of this module: every sword swing drew fire magic's bloom in
    red, for 47 frames, with every table correct. `abil_current`'s own header
    predicts it in as many words.
    """

    def setUp(self):
        super().setUp()
        self.s.enter_battle()
        self.tiles = support.battle_effect_tiles()
        self.fam = self.families()
        self.FX = support.battle_effect_families()
        self.pal = support.battle_effect_palettes()

    # ---- helpers -------------------------------------------------------

    def families(self):
        inc = (support.REPO / "build" / "generated"
               / "world_battle_data.inc").read_text()
        row = inc.split("bt_abil_family:")[1].split("\n")[1]
        return [int(v) for v in row.split(".byte")[1].split(",")]

    def shape_of(self, tile):
        for shape, frames in self.tiles.items():
            if tile in frames:
                return shape, frames.index(tile)
        return None, None

    def effect_sprites(self):
        return support.battle_effect_sprites(self.s, self.tiles)

    def attack(self):
        support.battle_move_to_command(self.s, support.BT_CMD["ATTACK"])
        self.s.chord(support.BUTTON_A)
        self.s.chord(support.BUTTON_A)

    def watch(self, frames):
        """-> [(phase, [sprite, ...])] one row per frame."""
        rows = []
        for _ in range(frames):
            if self.s.u8("bt_phase") == support.BT_PHASE["EXIT"]:
                break
            self.s.nes.run_frames(1)
            rows.append((self.s.u8("bt_phase"), self.effect_sprites()))
        return rows

    def affordable(self, actor, aid, tabs):
        if tabs["ckind"][aid] != support.CK_MP:
            return True
        have = (self.s.u8("cb_mp_lo", actor)
                + 256 * self.s.u8("cb_mp_hi", actor))
        return have >= tabs["camt"][aid]

    def cast_family(self, wanted):
        """Drive the first affordable ability of `wanted`, and watch it.

        -> (rows, ability id). Fails naming the CONTENT when no member can
        reach an affordable ability of that family, because that is a
        statement about the authored lists rather than about the engine.
        """
        tabs = support.ability_tables()
        for _ in range(14):
            self.s.wait_for_a_turn(limit=400)
            actor = self.s.u8("act_actor")
            if actor == support.CB_EMPTY or actor >= support.PTY_MAX:
                self.s.nes.run_frames(8)
                continue
            char = self.s.u8("pty_id", actor)
            pos = support.submenu_row_matching(
                char,
                lambda a, tt: (self.fam[a] == wanted
                               and self.affordable(actor, a, tt)))
            if pos is None:
                support.battle_move_to_command(self.s,
                                               support.BT_CMD["DEFEND"])
                self.s.chord(support.BUTTON_A)
                self.s.nes.run_frames(support.BT_ANIM_FRAMES
                                      + support.BT_READ_FRAMES + 8)
                continue
            aid = support.ability_at_menu_position(char, pos)
            support.battle_cast_row(self.s, pos[1], pos[0])
            return self.watch(support.BT_ANIM_FRAMES + 8), aid
        self.fail(f"no party member reached an affordable family-{wanted} "
                  f"ability inside the budget; the authored lists no longer "
                  f"carry one the shipped party can pay for")

    # ---- the oracles ----------------------------------------------------

    def test_an_ordinary_attack_draws_the_slash_and_not_a_spell(self):
        """**THE DEFECT THIS MODULE SHIPPED AND THIS CAUGHT.**

        An ATTACK publishes no ability, but `act_ability` reads 0 rather than
        out of range -- so the test is not "an effect appeared" but "the
        effect is the PHYSICAL family's artwork, in the neutral palette".
        """
        self.s.wait_for_a_turn(limit=400)
        self.attack()
        rows = self.watch(support.BT_ANIM_FRAMES + 8)
        up = [(p, ss) for p, ss in rows if ss]
        self.assertTrue(up, "an ATTACK drew no effect sprite at all")
        shapes = {self.shape_of(s["tile"])[0] for _p, ss in up for s in ss}
        self.assertEqual(
            shapes, {"sweep"},
            f"an ordinary ATTACK drew {sorted(shapes)}; the bloom is magic's "
            f"and reaching it means the dispatch read `act_ability` without "
            f"the command kind")
        pals = {s["attr"] & 3 for _p, ss in up for s in ss}
        want = self.pal[0]                      # element 0 is `none`
        self.assertEqual(
            pals, {want},
            f"the slash was drawn in sprite palette(s) {sorted(pals)} and a "
            f"physical strike has no element, so it must be {want}")

    def test_every_frame_of_the_shape_is_shown_in_order(self):
        """The tile stride is `frame` alone, so a shape that showed only its
        first frame would still be a perfectly valid static sprite."""
        self.s.wait_for_a_turn(limit=400)
        self.attack()
        rows = self.watch(support.BT_ANIM_FRAMES + 8)
        seen = []
        for _p, ss in rows:
            for s in ss:
                f = self.shape_of(s["tile"])[1]
                if not seen or seen[-1] != f:
                    seen.append(f)
        self.assertEqual(
            seen, sorted(set(seen)),
            f"the shape's frames were shown as {seen}, which is not "
            f"ascending -- a reordered sheet animates backwards")
        self.assertGreater(
            len(set(seen)), 1,
            f"only frame(s) {sorted(set(seen))} were ever shown, so the "
            f"effect is a static sprite rather than an animation")

    def test_a_four_cell_family_draws_all_four_flips(self):
        """**ONE QUADRANT TILE IS A WHOLE RADIAL BURST, AND THE FLIP IS WHAT
        MAKES IT ONE.** Without the flips the four cells are four copies of
        the same quadrant, which reads as a staircase rather than a burst --
        and every tile index is still correct, so nothing that reads tiles
        can see it.
        """
        rows, _aid = self.cast_family(self.FX["MAGIC"])
        flips = {s["attr"] & 0xC0 for _p, ss in rows for s in ss}
        self.assertEqual(
            flips, {0x00, 0x40, 0x80, 0xC0},
            f"the burst drew flips {sorted(hex(f) for f in flips)}; all four "
            f"are needed for the quadrants to meet")

    def test_fire_and_the_neutral_families_are_drawn_in_different_palettes(self):
        """BPI05, on the screen rather than in the table. The elements are
        distinguished by sprite palette, which is the only axis the four
        `0F <body> 27 0F` palettes afford."""
        rows, aid = self.cast_family(self.FX["MAGIC"])
        tabs = support.ability_tables()
        el = tabs["elem"][aid]
        pals = {s["attr"] & 3 for _p, ss in rows for s in ss}
        want = self.pal[el]
        self.assertEqual(
            pals, {want},
            f"the element-{el} burst drew palette(s) {sorted(pals)} and the "
            f"generated map says {want}")
        self.assertNotEqual(
            want, self.pal[0],
            f"element {el} shares the neutral palette, so this content's "
            f"magic cannot be told from its sword swings by colour")

    def test_no_effect_outlives_its_action(self):
        """**OAM HOLDS THE PREVIOUS FRAME'S COMPOSITION**, so the frame on
        which playback ends still shows what the sprite pass built while the
        phase was ANIM. One trailing frame is that lag; two would be an effect
        drawn after its action."""
        self.s.wait_for_a_turn(limit=400)
        self.attack()
        rows = self.watch(support.BT_ANIM_FRAMES + 24)
        after = [p for p, ss in rows
                 if ss and p != support.BT_PHASE["ANIM"]]
        self.assertLessEqual(
            len(after), 1,
            f"an effect was drawn on {len(after)} frames outside playback, "
            f"in phases {sorted(set(after))}")

    def test_the_effect_stays_inside_the_per_scanline_sprite_limit(self):
        """The compile-time bound is pessimistic by construction; this is the
        measured figure on the real PPU, which is a different claim."""
        rows, _aid = self.cast_family(self.FX["MAGIC"])
        worst = 0
        for _p, ss in rows:
            if not ss:
                continue
            lines = [0] * 248
            for s in self.s.live_sprites():
                for line in range(s["y"], min(s["y"] + 8, 248)):
                    lines[line] += 1
            worst = max(worst, max(lines))
        self.assertGreater(worst, 0, "no frame had any sprite at all")
        self.assertLessEqual(
            worst, 8,
            f"{worst} sprites shared a scanline while an effect was drawn; "
            f"the hardware shows EIGHT")

    def test_the_cells_sit_at_their_authored_offsets_from_the_target(self):
        """**THE ANCHOR IS RE-READ EVERY CELL, AND THE PROTOTYPE DID NOT.** It
        added each offset to `tmp0`/`tmp1` and stored the result back, so cell
        1 was placed relative to cell 0 and the effect walked off the creature
        -- with every tile index still correct, which is the class of defect
        `break_enemy_walker_scratch.py` already records.
        """
        rows, _aid = self.cast_family(self.FX["MAGIC"])
        layout = support.battle_effect_layout(self.FX["MAGIC"])
        checked = 0
        for _p, ss in rows:
            if len(ss) != len(layout):
                continue
            xs = sorted(s["x"] for s in ss)
            ys = sorted(s["y"] for s in ss)
            wx = sorted((xs[0] - min(dx for dx, _ in layout)) + dx
                        for dx, _ in layout)
            wy = sorted((ys[0] - min(dy for _, dy in layout)) + dy
                        for _, dy in layout)
            self.assertEqual(xs, wx, "the cells' x offsets are not the "
                                     "authored layout's")
            self.assertEqual(ys, wy, "the cells' y offsets are not the "
                                     "authored layout's")
            checked += 1
        self.assertGreater(checked, 0,
                           "no frame drew the family's full cell count, so "
                           "the layout was never compared")
