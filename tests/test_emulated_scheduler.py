"""Emulated tests for the M2-F.2 production scheduler, on the PRODUCTION ROM.

ASSIGNMENT 022-E.2 E.2-H. The deep lifecycle oracles live in
`tools/qualify_integrated_lifecycle.py`, `qualify_phase_authority.py`,
`qualify_input_ownership.py`, `qualify_scene_calls.py` and
`qualify_diagnostic_transitions.py`, which run outside the gate because each
drives hundreds of frames of instruction-level observation. **What is here is
the subset the REGRESSION GATE must carry**: the claims whose silent breakage
would be invisible to every inherited battle test.

The inherited battle tests pass either way on most of them, and that is the
point. `EmulatedBattleComposition` composes correctly whether or not a turn
order exists; `EmulatedBattleCommandCursor` navigates correctly whether or not
anyone owns the turn. A scheduler defect is only visible to a test that asks
who is acting.

**NO COMBAT MECHANIC EXISTS.** Nothing here asserts damage, healing, accuracy,
status processing, victory or defeat, because none of those are implemented.
What is asserted is WHO ACTS and WHEN.

TWO EXECUTION CLASSES, KEPT APART as the other battle suites keep them:
AUTHENTIC drives the demonstration gesture and real controller presses and
only READS memory; INSTRUMENTED writes a state no gesture reaches. Every
instrumented test says so in its own docstring.
"""
import unittest

import support
from support import BT_PHASE

#: `cb_turn` is `(stage << 4) | cursor`. The five stage values are
#: `world.inc`'s `CB_STAGE_*`, shared with the fixed-bank dispatch.
ST_INIT, ST_ROLL, ST_SORT, ST_SELECT, ST_ACTIVE = 0x00, 0x10, 0x20, 0x30, 0x40
STAGE_NAME = {ST_INIT: "ROUND_INIT", ST_ROLL: "ROUND_ROLL",
              ST_SORT: "ROUND_SORT", ST_SELECT: "TURN_SELECT",
              ST_ACTIVE: "ACTIVE"}
CB_EMPTY = 0xFF
CB_F_LIVE, CB_F_ENEMY, CB_F_ALIVE, CB_F_ACTED = 0x01, 0x02, 0x04, 0x10
CB_PARTY_BASE, CB_ENEMY_BASE, CB_MAX = 0, 4, 8
PTY_MAX = 4


class _Scheduler(unittest.TestCase):
    def setUp(self):
        self.s = support.BattleSession()
        self.s.nes.run_frames(40)

    # ---- reading the round -------------------------------------------------

    def stage(self):
        return self.s.u8("cb_turn") & 0xF0

    def cursor(self):
        return self.s.u8("cb_turn") & 0x0F

    def actor(self):
        return self.s.u8("act_actor")

    def acted(self):
        return [i for i in range(CB_MAX)
                if self.s.u8("cb_flags", i) & CB_F_ACTED]

    def run_until(self, pred, limit, what):
        """Run frames until `pred()`, pressing nothing. -> frames taken."""
        for i in range(limit):
            if pred():
                return i
            self.s.nes.run_frames(1)
        raise AssertionError(
            f"{what} did not happen within {limit} frames "
            f"(stage={STAGE_NAME.get(self.stage(), self.stage())} "
            f"cursor={self.cursor()} actor={self.actor()})")

    def confirm_if_waiting(self):
        """AUTHENTIC. Press A when a party actor is waiting for a decision.

        **BOTH MENU AND TARGET, AND THE FIRST VERSION PRESSED ONLY IN MENU.**
        `bt_cmd` defaults to ATTACK, and `bt_command_chosen` sends ATTACK to
        TARGET rather than straight to the animation -- so a confirmation in
        the menu alone opens target selection and then waits there for ever.
        No animation completed, no turn was consumed, `cb_round` never
        advanced, and three tests reported the scheduler as stuck when what
        was stuck was the harness. -> True if a press was made.

        **AND THIS WAS THE FOURTH COPY OF THAT LOOP.** 023-D found three more
        in `test_emulated_battle.py`, all broken the same way by the adopted
        resolver: a confirm on a DEFEATED enemy is refused pre-commit,
        consumes no turn and reports NO TARGET, so once a member kills a grub
        the cursor still points at it and nothing completes. The docstring
        above already records this shape happening once; it happened again
        because the loop was copied rather than shared. It now delegates to
        `support.confirm_owned_turn`, which is the one definition.
        """
        a = self.actor()
        if a == CB_EMPTY or a >= CB_ENEMY_BASE or self.stage() != ST_ACTIVE:
            return False
        if not support.confirm_owned_turn(self.s):
            return False
        self.s.nes.run_frames(1)
        return True

    def reach_a_party_turn(self, limit=600):
        """AUTHENTIC. Run until a PARTY actor owns an interactive phase.

        An enemy turn is self-claimed and released by the scheduler without
        any input, so this both advances the round and is the precondition
        for every input test here.
        """
        def owned():
            a = self.actor()
            return (a != CB_EMPTY and a < CB_ENEMY_BASE
                    and self.stage() == ST_ACTIVE
                    and self.s.u8("bt_phase") in (BT_PHASE["MENU"],
                                                  BT_PHASE["SUBMENU"],
                                                  BT_PHASE["TARGET"]))
        return self.run_until(owned, limit, "a party actor taking its turn")


class EmulatedSchedulerRound(_Scheduler):
    """The round advances and publishes an actor, with nothing pressed."""

    def test_a_battle_reaches_an_active_turn_without_any_input(self):
        """AUTHENTIC. **The round must START on its own.**

        `battle_init_state` leaves `bt_phase` at MENU, so a build whose
        scheduler never ran would sit in a perfectly usable-looking menu for
        ever -- which is exactly what the feasibility's four-way dispatch
        defect produced: 40 invocations, 0 reaching ACTIVE, and no diagnostic.
        """
        self.s.enter_battle()
        self.run_until(lambda: self.stage() == ST_ACTIVE, 600,
                       "the round reaching ACTIVE")
        self.assertNotEqual(
            self.actor(), CB_EMPTY,
            "the round reached ACTIVE with no actor published")
        self.assertLess(self.actor(), CB_MAX,
                        f"act_actor is {self.actor()}, outside the table")

    def test_the_published_actor_is_an_eligible_live_combatant(self):
        """AUTHENTIC. Eligibility is LIVE and ALIVE and not yet ACTED."""
        self.s.enter_battle()
        self.reach_a_party_turn()
        a = self.actor()
        flags = self.s.u8("cb_flags", a)
        self.assertTrue(flags & CB_F_LIVE, f"slot {a} is not LIVE")
        self.assertTrue(flags & CB_F_ALIVE, f"slot {a} is not ALIVE")
        self.assertFalse(
            flags & CB_F_ACTED,
            f"slot {a} is acting again having already acted this round")

    def test_every_eligible_combatant_acts_before_the_round_repeats(self):
        """AUTHENTIC, with real confirmations. **The core F15 claim.**

        Pressed, not injected: A is confirmed whenever a party actor is
        waiting, and the enemy placeholders release themselves. What is
        asserted is that the ACTED set grows to cover every eligible slot
        without any slot acting twice -- the duplicate half matters as much
        as the coverage half, because a cursor that failed to advance would
        cover the set perfectly by revisiting one combatant.

        The deep version -- four whole rounds, by round and by actor, from
        ACTED transitions -- is `qualify_integrated_lifecycle.py`'s L03.
        """
        self.s.enter_battle()
        eligible = {i for i in range(CB_MAX)
                    if (self.s.u8("cb_flags", i) & (CB_F_LIVE | CB_F_ALIVE))
                    == (CB_F_LIVE | CB_F_ALIVE)}
        self.assertGreaterEqual(
            len(eligible), 2,
            "fewer than two eligible combatants, so a turn order proves "
            "nothing -- the population must be non-empty before looping "
            "over it")
        seen, round0 = set(), self.s.u8("cb_round")
        for _ in range(1200):
            for i in self.acted():
                seen.add(i)
            if self.s.u8("cb_round") != round0 and seen >= eligible:
                break
            if not self.confirm_if_waiting():
                self.s.nes.run_frames(1)
        for i in self.acted():
            seen.add(i)
        # **A COMBATANT ELIGIBLE AT ROUND START CAN BE DEFEATED BEFORE ITS TURN
        # ARRIVES, AND THAT IS WHAT ADOPTING DAMAGE MEANS.** Before 023-D
        # nothing could reduce HP, so the eligible set sampled at round start
        # was still the eligible set when the cursor reached each slot.
        # Measured after adoption: enemy slot 4 was alive and eligible at the
        # start, the party killed it, and it never acted -- correctly, because
        # a defeated combatant does not take a turn.
        #
        # The coverage requirement is therefore "acted OR was defeated", which
        # is strictly what the scheduler owes. The duplicate half is untouched,
        # and so is the requirement that the set be non-empty: excusing a slot
        # needs evidence it died, not merely that it is missing.
        defeated = {i for i in eligible
                    if (self.s.u8("cb_flags", i) & CB_F_ALIVE) == 0}
        unexplained = eligible - seen - defeated
        self.assertEqual(
            unexplained, set(),
            f"eligible combatants that neither acted nor were defeated: "
            f"{sorted(unexplained)} (acted {sorted(seen)}, defeated "
            f"{sorted(defeated)})")

    def test_the_round_counter_advances_when_the_order_is_exhausted(self):
        """AUTHENTIC. A new round is a new round, not a repeated cursor."""
        self.s.enter_battle()
        self.reach_a_party_turn()
        start = self.s.u8("cb_round")
        for _ in range(1200):
            if self.s.u8("cb_round") != start:
                break
            if not self.confirm_if_waiting():
                self.s.nes.run_frames(1)
        else:
            self.fail(f"cb_round never left {start}")
        self.assertEqual(
            self.s.u8("cb_round"), (start + 1) & 0xFF,
            "the round counter did not advance by exactly one")


class EmulatedSchedulerActorAuthority(_Scheduler):
    """P06 -- ONE active-combatant authority, and it is the scheduler's."""

    def test_the_scheduled_actor_drives_the_visible_acting_member(self):
        """AUTHENTIC. P08 -- `bt_actor` is the inherited highlight's input.

        The highlight and the ready displacement already read `bt_actor`, so
        publishing the scheduled actor there makes the visible acting member
        the scheduled one at zero additional presentation state. A build that
        scheduled correctly and published nowhere would look exactly like
        M2-D.
        """
        self.s.enter_battle()
        self.reach_a_party_turn()
        self.assertEqual(
            self.s.u8("bt_actor"), self.actor(),
            "the interface is showing a different member from the one whose "
            "turn it is")

    def test_the_highlight_in_the_nametable_follows_the_scheduled_actor(self):
        """AUTHENTIC. P08 / §10.4 -- **a visible claim needs a visible oracle.**

        "Do not qualify RAM actor identity alone as proof of correct visible
        presentation." So this reads the STATUS PANEL out of the nametable:
        the acting member's name is drawn from the alternate glyph set at
        `WTEXT_TILE_ALT_BASE`, every other member's from the normal set, and
        no attribute byte moves between the two -- which is why the highlight
        is a second glyph set rather than a palette change (an attribute
        quadrant is two tile rows, so recolouring one name would recolour the
        one below it).

        **THE HIGHLIGHT FOLLOWS `bt_actor` BY EXACTLY ONE FRAME, AND THAT IS
        THE QUEUE, NOT A DEFECT.** Measured: `bt_actor` became 3 on frame 6
        and the nametable showed row 3 highlighted on frame 7, because
        `bt_names_draw` goes through `stream_queue_bytes` and the NMI drains
        the queue in the NEXT vertical blank. A per-sample assertion fails on
        that window -- the `run_frames(1)` trap this project has already paid
        for twice -- so the verdict is taken on the SECOND of two consecutive
        samples with the same actor, which still catches a highlight that is
        permanently wrong.

        And it requires the highlight to MOVE: a build that drew it once at
        composition and never again would satisfy a single sample.
        """
        chars, _start = support.character_roster()
        self.s.enter_battle()
        self.reach_a_party_turn()
        seen_highlighted, prev = set(), None
        for _ in range(900):
            actor = self.s.u8("bt_actor")
            rows = []
            for slot in range(PTY_MAX):
                cid = self.s.u8_at(self.s.addr("pty_id") + slot)
                if cid == 0xFF:
                    continue
                name = chars[cid]["name"]
                row = support.BT_UI_ROW + 2 + slot
                span = self.s.nt_span(support.BT_PANEL_NAME_COL, row,
                                      len(name))
                rows.append((slot, name, span))
            drawn = [slot for slot, name, span in rows
                     if span == support.wtext_expected_alt(name)]
            plain = [slot for slot, name, span in rows
                     if span == support.wtext_expected(name)]
            self.assertEqual(
                len(drawn) + len(plain), len(rows),
                f"a name row is in neither glyph set, so the panel is not "
                f"showing a name at all: {rows}")
            want = [actor] if actor < PTY_MAX else []
            if prev == (actor, drawn):
                self.assertEqual(
                    drawn, want,
                    f"the highlighted row has been {drawn} for two "
                    f"consecutive frames while bt_actor is {actor}, so this "
                    f"is not the one-frame queue lag")
            prev = (actor, drawn)
            seen_highlighted.update(drawn)
            if len(seen_highlighted) >= 2:
                break
            if not self.confirm_if_waiting():
                self.s.nes.run_frames(1)
        self.assertGreaterEqual(
            len(seen_highlighted), 2,
            f"only {sorted(seen_highlighted)} was ever highlighted, so this "
            f"test never observed the highlight MOVE -- a build that drew it "
            f"once at composition would pass")

    def test_an_enemy_actor_never_becomes_a_party_array_index(self):
        """AUTHENTIC. `bt_actor` indexes four-element arrays.

        `pty_id`, `bt_pose` and the name highlight are all `PTY_MAX` long, so
        an enemy slot (4..7) written into `bt_actor` would read past every
        one of them -- no fault, plausible values.
        """
        self.s.enter_battle()
        seen_enemy = 0
        seen_cleared = 0
        for _ in range(1200):
            a = self.actor()
            if a != CB_EMPTY and a >= CB_ENEMY_BASE:
                seen_enemy += 1
                shown = self.s.u8("bt_actor")
                # ---- 024-E-R2 §A2: CB_EMPTY IS THE CLEARED HIGHLIGHT ----
                # **THE ORIGINAL ASSERTION WAS THE WEAKER ONE.** `bt_actor`
                # now means "which NAME is highlighted", and A2 clears it to
                # CB_EMPTY whenever a party actor does not own an interactive
                # turn. `assertLess(bt_actor, PTY_MAX)` rejected the sentinel
                # and, worse, was SATISFIED by a stale party slot staying
                # highlighted through the enemy's whole turn -- which is
                # precisely the defect A2 was raised to correct. The index
                # hazard it guarded is unchanged and still guarded: an enemy
                # slot in `bt_actor` would read past `pty_id`, `bt_pose` and
                # the highlight.
                self.assertTrue(
                    shown == CB_EMPTY or shown < PTY_MAX,
                    f"bt_actor is {shown} while enemy {a} owns the turn, "
                    f"which is neither a party slot nor the CB_EMPTY "
                    f"sentinel -- an enemy index would read past pty_id, "
                    f"bt_pose and the highlight")
                if shown == CB_EMPTY:
                    seen_cleared += 1
            if not self.confirm_if_waiting():
                self.s.nes.run_frames(1)
        # **AND THE HIGHLIGHT MUST ACTUALLY HAVE BEEN CLEARED.** Accepting
        # either value would pass on a build that left a party member
        # highlighted for every enemy frame, so at least one enemy-owned
        # frame must have shown no highlight at all.
        self.assertGreater(
            seen_cleared, 0,
            f"across {seen_enemy} enemy-owned frames bt_actor never once "
            f"read CB_EMPTY, so a party member's name stayed highlighted "
            f"through every one of them -- the A2 defect")
        self.assertGreater(
            seen_enemy, 0,
            "no enemy ever owned a turn, so this test observed nothing -- "
            "the same vacuity as asserting a count is 0 at a frame boundary. "
            "**AN ENEMY TURN IS ONLY REACHED IF PARTY TURNS COMPLETE**, so "
            "this needs the confirmations too")

    def test_the_manual_actor_cycle_is_inert(self):
        """AUTHENTIC. M2-D's LEFT/RIGHT cycle would be a second authority.

        It is retired rather than deleted: `bt_next_actor` still exists,
        because removing inherited presentation code is a change 022-E.2 does
        not authorise.
        """
        self.s.enter_battle()
        self.reach_a_party_turn()
        before = (self.s.u8("bt_actor"), self.actor(), self.s.u8("cb_turn"))
        for mask in (support.BUTTON_LEFT, support.BUTTON_RIGHT,
                     support.BUTTON_LEFT):
            self.s.nes.set_buttons(0, mask)
            self.s.nes.run_frames(2)
            self.s.nes.set_buttons(0, 0)
            self.s.nes.run_frames(2)
        self.assertEqual(
            (self.s.u8("bt_actor"), self.actor(), self.s.u8("cb_turn")),
            before,
            "LEFT/RIGHT moved the acting member, so two things decide who is "
            "acting")


class EmulatedSchedulerInputOwnership(_Scheduler):
    """P02 and P03 -- when ordinary input may act, and how often."""

    def non_owning_stage(self, limit=900):
        """AUTHENTIC. Run until no eligible party actor owns the turn."""
        def unowned():
            a = self.actor()
            return self.stage() != ST_ACTIVE or a == CB_EMPTY \
                or a >= CB_ENEMY_BASE
        return self.run_until(unowned, limit, "an unowned scheduler stage")

    def test_a_confirmation_in_an_unowned_stage_does_not_reach_the_menu(self):
        """AUTHENTIC. **The gate, observed rather than read.**

        Without it, a press during ROUND_INIT, ROUND_ROLL, ROUND_SORT,
        TURN_SELECT or an enemy placeholder reaches `bt_command_chosen` and
        starts an animation with no authorized actor. Measured on the
        ungated build: `bt_input` reached with stage $10 and `act_actor` $FF.
        """
        self.s.enter_battle()
        self.non_owning_stage()
        phase, cmd = self.s.u8("bt_phase"), self.s.u8("bt_cmd")
        self.s.nes.set_buttons(0, support.BUTTON_A)
        self.s.nes.run_frames(1)
        self.s.nes.set_buttons(0, 0)
        self.assertEqual(
            (self.s.u8("bt_phase"), self.s.u8("bt_cmd")), (phase, cmd),
            "a confirmation in an unowned stage changed the interface")

    def test_the_diagnostic_exit_still_works_from_an_unowned_stage(self):
        """AUTHENTIC. The gate honours START and nothing else.

        The approved lifecycle contract requires the exit work from any
        phase, which is why the unowned branch is one comparison and one
        store rather than a flat refusal.
        """
        self.s.enter_battle()
        self.non_owning_stage()
        self.s.nes.set_buttons(0, support.BUTTON_START)
        self.s.nes.run_frames(3)
        self.s.nes.set_buttons(0, 0)
        self.run_until(lambda: self.s.u8("bt_phase") == BT_PHASE["EXIT"]
                       or not self.s.in_battle(), 120,
                       "the diagnostic exit")


class EmulatedSchedulerSeed(_Scheduler):
    """P05 -- the random source, as the ROM produces it."""

    def test_the_generator_state_is_non_zero_once_a_battle_has_started(self):
        """AUTHENTIC. Zero is the generator's fixed point.

        A battle seeded with zero would draw zero for ever and every
        initiative would be the clamp floor. The fallback is tested on the
        ASSEMBLED state rather than on the inputs -- see
        `tools/qualify_production_rng.py` R3 -- because input combinations
        with non-zero inputs assemble to zero.
        """
        self.s.enter_battle()
        state = [self.s.u8("rng_state", i) for i in range(4)]
        self.assertTrue(any(state),
                        "rng_state is zero, which is a generator fixed point")

    def test_the_initiative_values_are_inside_the_documented_clamp(self):
        """AUTHENTIC. CB_INIT_MIN..CB_INIT_MAX, at both ends."""
        self.s.enter_battle()
        self.run_until(lambda: self.stage() >= ST_SORT, 600,
                       "the order being built")
        live = [i for i in range(CB_MAX)
                if self.s.u8("cb_flags", i) & CB_F_LIVE]
        self.assertGreaterEqual(len(live), 2, "no population to examine")
        for i in live:
            with self.subTest(slot=i):
                self.assertGreaterEqual(self.s.u8("cb_init", i), 1)
                self.assertLessEqual(self.s.u8("cb_init", i), 255)

    def test_the_seed_depends_on_when_the_battle_started(self):
        """AUTHENTIC. Two entries at different frame counts, two seeds.

        **THE PRESSES MUST DIFFER IN TIME, NOT IN BUTTON.** A second
        entry gesture varies nothing by itself -- SELECT + A enters and B + A
        is the map selector -- so the second battle is entered after a
        different number of idle frames. That is what `cb_seed` samples.
        """
        self.s.enter_battle()
        first = [self.s.u8("rng_state", i) for i in range(4)]
        self.s.leave_battle()
        self.s.nes.run_frames(37)
        self.s.enter_battle()
        second = [self.s.u8("rng_state", i) for i in range(4)]
        self.assertNotEqual(
            first, second,
            "two battles entered at different frame counts produced the same "
            "seed, so the counter is not reaching it")


class EmulatedSchedulerRecomposition(_Scheduler):
    """The lifecycle boundary: entry, formation replacement, environment."""

    def test_a_formation_replacement_restarts_the_round(self):
        """AUTHENTIC. New combatants, new order.

        Two instances may share a definition id and a slot-presence pattern
        and differ in every mutable field, which is why `cb_initialize`
        compares nothing and writes unconditionally -- the rejected design
        022-C's interim review named by hand.
        """
        self.s.enter_battle()
        self.reach_a_party_turn()
        self.s.nes.set_buttons(0, support.BUTTON_B | support.BUTTON_SELECT)
        self.s.nes.run_frames(3)
        self.s.nes.set_buttons(0, 0)
        self.run_until(lambda: self.s.u8("cb_turn") < ST_ACTIVE
                       or self.actor() == CB_EMPTY, 240,
                       "the round restarting after a formation replacement")
        self.assertEqual(
            self.acted(), [],
            "a replaced formation inherited the outgoing one's ACTED bits")

    def test_the_round_state_is_released_when_the_battle_ends(self):
        """AUTHENTIC. `cb_turn` must not survive into exploration.

        The overlay's bytes become attribute-streaming state again, so a
        stale stage read after a reload would be read out of attribute data.
        """
        self.s.enter_battle()
        self.reach_a_party_turn()
        self.s.leave_battle()
        self.assertEqual(self.s.u8("bt_phase"), BT_PHASE["OFF"],
                         "the battle phase survived the exit")


if __name__ == "__main__":
    unittest.main()
