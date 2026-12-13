"""Emulated tests for the M2-F.1 combatant model, on the PRODUCTION ROM.

ASSIGNMENT 022-C §13, and the 022-C interim implementation review §3. There is
no combat fixture: the model is established by production code in the shipped
ROM, so what a test drives is the demonstration gesture an Executive would
use, plus instrumented writes for the states no gesture reaches quickly.

TWO EXECUTION CLASSES, KEPT APART, as `test_emulated_battle.py` keeps them:

  * AUTHENTIC -- the gesture is pressed and the test only READS memory.
    Battle entry, the party snapshot, the enemy roster, and the gesture-driven
    formation and environment changes.
  * INSTRUMENTED -- memory is written so that a state the engine cannot be
    asked to produce can be examined: a poisoned overlay, a depleted enemy, a
    stale mark, a status that no mechanic can apply because no mechanic
    exists.

**NO MECHANIC EXISTS, SO EVERY "STALE STATE" CASE MUST BE INJECTED.** M2-F.1
has no damage, no statuses and no marks; a test that waited for a battle to
produce a wounded enemy would wait for ever and pass vacuously. Injection is
the only way to prove the replacement path clears what a later milestone will
put there, and that is exactly what the interim review §3 asks for.

THE EXPECTED VALUES ARE INDEPENDENT. `support.enemy_definitions` and
`support.formation_roster` read the authored JSON the asset compiler consumed
-- not the generated include, not the ROM.
"""
import unittest

import support


class _Combat(unittest.TestCase):
    def setUp(self):
        self.s = support.BattleSession()
        self.s.nes.run_frames(40)
        self.res = support.battle_resources()

    # ---- reading the model -------------------------------------------------

    def slot(self, i):
        """-> {field: value} for one combatant slot, all twenty arrays."""
        return {n: self.s.u8(n, i) for n in support.CB_ARRAYS}

    def model(self):
        """-> the whole 235-byte model as a list of ints.

        Read by ADDRESS from the overlay base rather than field by field, so
        a byte that belongs to no field would still be captured. The ledger's
        completeness is `HostCombatOverlayLedger`'s subject; this is the
        value oracle.
        """
        base = self.s.addr("cbv_base")
        return [self.s.nes.cpu_read(base + i) for i in range(support.CBV_SIZE)]

    # ---- instrumented helpers, labelled ------------------------------------

    def poison_overlay(self, value):
        """INSTRUMENTED. Fill all 288 overlay bytes before a battle starts.

        **THIS IS THE REVIEW §2 ORACLE.** During exploration those bytes are
        attribute-streaming state, and attribute data is perfectly capable of
        reading as a plausible combatant: `cb_id` could hold 2, `cb_flags`
        could hold LIVE|ALIVE, `cb_hp_lo` could hold 90. Initialization must
        not inspect any of it, so the model after entry must be identical
        whatever was there.
        """
        s = self.s
        base = s.addr("bov_base")
        for i in range(support.BOV_SIZE):
            s.nes.cpu_write(base + i, value)

    def select_formation_by_gesture(self, times=1):
        """AUTHENTIC. B held + SELECT, the production formation selector.

        Not `bt_sel` written directly: the whole point of these tests is the
        path a player takes, and the selector is what raises BT_F_NEWFORM.
        """
        s = self.s
        for _ in range(times):
            was = s.u8("bt_sel")
            s.chord(support.BUTTON_B | support.BUTTON_SELECT)
            for _ in range(240):
                s.nes.run_frames(1)
                if s.u8("bt_sel") != was \
                        and s.u8("bt_flags") & support.BT_F_REDRAW == 0 \
                        and s.u8("ppu_mask") != 0:
                    break
            else:
                self.fail("the formation selector never completed")
            s.nes.run_frames(4)

    def select_environment_by_gesture(self):
        """AUTHENTIC. SELECT alone, which must NOT raise BT_F_NEWFORM."""
        s = self.s
        was = s.u8("bt_sel")
        s.chord(support.BUTTON_SELECT)
        for _ in range(240):
            s.nes.run_frames(1)
            if s.u8("bt_sel") != was \
                    and s.u8("bt_flags") & support.BT_F_REDRAW == 0 \
                    and s.u8("ppu_mask") != 0:
                break
        else:
            self.fail("the environment selector never completed")
        s.nes.run_frames(4)

    def form(self):
        return self.s.u8("bt_sel") >> 4


# ============================================================== authentic ==

class EmulatedCombatInitialization(_Combat):
    """§13: every field of every slot, after a battle entry. AUTHENTIC."""

    def test_the_party_slots_are_derived_from_persistent_party_state(self):
        s = self.s
        before = {n: [s.u8(n, i) for i in range(support.PTY_MAX)]
                  for _c, n in support.CB_STAT_FROM_PARTY}
        s.enter_battle()
        for i in range(support.PTY_MAX):
            with self.subTest(slot=i):
                pid = s.u8("pty_id", i)
                if pid == support.PTY_EMPTY:
                    self.assertEqual(s.u8("cb_id", i), support.CB_EMPTY)
                    self.assertEqual(s.u8("cb_flags", i), 0,
                                     "an unoccupied party slot is LIVE")
                    continue
                self.assertEqual(s.u8("cb_id", i), pid,
                                 "the combatant's identity is not the "
                                 "party member's character id")
                self.assertEqual(s.u8("cb_hp_lo", i), s.u8("pty_hp_lo", i))
                self.assertEqual(s.u8("cb_hp_hi", i), s.u8("pty_hp_hi", i))
                for cb, pty in support.CB_STAT_FROM_PARTY:
                    self.assertEqual(
                        s.u8(cb, i), before[pty][i],
                        f"{cb} of slot {i} is not the member's {pty}")

    def test_the_effective_statistic_currently_equals_the_base(self):
        """And the day it stops, this test says so rather than nothing.

        `PARTY_STATE.md` §4 forbids finalizing equipment effects, so there is
        no formula and the snapshot is the base value. `init_party` is the one
        place a formula will go; pinning the current identity means adding
        one cannot silently do nothing.
        """
        s = self.s
        s.enter_battle()
        for i in range(support.PTY_MAX):
            if s.u8("pty_id", i) == support.PTY_EMPTY:
                continue
            for cb, pty in support.CB_STAT_FROM_PARTY:
                self.assertEqual(
                    s.u8(cb, i), s.u8(pty, i),
                    f"{cb} differs from {pty}: an equipment formula has "
                    f"appeared, which M2-F.1 does not authorise -- update "
                    f"this test deliberately")

    def test_a_party_member_is_live_and_alive(self):
        s = self.s
        s.enter_battle()
        seen = 0
        for i in range(support.PTY_MAX):
            if s.u8("pty_id", i) == support.PTY_EMPTY:
                continue
            seen += 1
            f = s.u8("cb_flags", i)
            self.assertTrue(f & support.CB_F_LIVE, f"slot {i} is not LIVE")
            self.assertFalse(f & support.CB_F_ENEMY,
                             f"slot {i} is flagged as an ENEMY")
            hp = s.u8("pty_hp_lo", i) | (s.u8("pty_hp_hi", i) << 8)
            self.assertEqual(bool(f & support.CB_F_ALIVE), hp != 0,
                             f"slot {i}: ALIVE disagrees with HP {hp}")
            for bit in (support.CB_F_DEFEND, support.CB_F_ACTED,
                        support.CB_F_FLED, support.CB_F_REVIVED):
                self.assertFalse(f & bit,
                                 f"slot {i} enters with a round bit set")
        self.assertGreater(seen, 0,
                           "no party member was occupied, so this test "
                           "asserted nothing -- `fresh()` lesson")

    def test_the_enemy_slots_are_the_selected_formation(self):
        s = self.s
        s.enter_battle()
        want = support.formation_roster(self.form())
        defs = support.enemy_definitions()
        for i, d in enumerate(want):
            slot = support.CB_ENEMY_BASE + i
            with self.subTest(slot=slot):
                self.assertEqual(s.u8("cb_id", slot), d,
                                 f"slot {slot} holds definition "
                                 f"{s.u8('cb_id', slot)}, not {d}")
                if d == support.CB_EMPTY:
                    self.assertEqual(s.u8("cb_flags", slot), 0)
                    continue
                name, cmb = defs[d]
                self.assertEqual(
                    s.u8("cb_hp_lo", slot) | (s.u8("cb_hp_hi", slot) << 8),
                    cmb["hp"], f"{name}'s HP")
                for cb, field in support.CB_STAT_FROM_EDEF:
                    self.assertEqual(s.u8(cb, slot), cmb[field],
                                     f"{name}'s {field}")
                f = s.u8("cb_flags", slot)
                self.assertTrue(f & support.CB_F_LIVE)
                self.assertTrue(f & support.CB_F_ENEMY,
                                f"slot {slot} is not flagged an enemy")
                self.assertTrue(f & support.CB_F_ALIVE,
                                "an authored HP of zero is refused by the "
                                "compiler, so every instance is alive")

    def test_the_enemy_ai_class_is_the_authored_one(self):
        s = self.s
        s.enter_battle()
        classes = ("passive", "aggressive", "caster", "support")
        defs = support.enemy_definitions()
        for i, d in enumerate(support.formation_roster(self.form())):
            slot = support.CB_ENEMY_BASE + i
            if d == support.CB_EMPTY:
                self.assertEqual(s.u8("cb_ai", slot), 0)
                continue
            self.assertEqual(s.u8("cb_ai", slot),
                             classes.index(defs[d][1]["ai"]))

    def test_a_party_slot_has_no_ai_class(self):
        s = self.s
        s.enter_battle()
        for i in range(support.PTY_MAX):
            self.assertEqual(s.u8("cb_ai", i), 0,
                             f"party slot {i} carries an AI class")

    def test_every_volatile_field_starts_cleared_and_the_mark_is_the_sentinel(self):
        """**$FF AND NOT ZERO FOR THE MARK**, which is 020-E.2's defect.

        `bt_mark` was "cleared" to 0, which is ENEMY 0 rather than none, and
        the Resonance icon appeared over an unrelated creature.
        """
        s = self.s
        s.enter_battle()
        for i in range(support.CB_MAX):
            with self.subTest(slot=i):
                for n in ("cb_init", "cb_tie", "cb_st_incap", "cb_st_speed",
                          "cb_st_pois_sil", "cb_st_blind", "cb_mark_meta",
                          "cb_limit"):
                    self.assertEqual(s.u8(n, i), 0,
                                     f"{n} of slot {i} is not cleared")
                self.assertEqual(s.u8("cb_mark", i), support.CB_NO_MARK,
                                 f"cb_mark of slot {i} is not CB_NO_MARK")

    def test_the_turn_order_is_the_identity_permutation(self):
        """A DEFINED ORDER, AND NOT A TURN ORDER.

        M2-F.1 has no initiative, so there is nothing to sort; the identity
        is a defined permutation, which is what makes a later `cb_order`
        consumer testable before the sort exists. The day initiative lands,
        this fails and says so.
        """
        s = self.s
        s.enter_battle()
        self.assertEqual([s.u8("cb_order", i) for i in range(support.CB_MAX)],
                         list(range(support.CB_MAX)))
        self.assertEqual(s.u8("cb_turn"), 0)
        self.assertEqual(s.u8("cb_round"), 0)
        self.assertEqual(s.u8("cb_outcome"), 0)

    def test_no_action_is_in_flight_and_the_slot_fields_are_the_sentinel(self):
        s = self.s
        s.enter_battle()
        for n in ("act_ability", "act_kind", "act_stage", "act_hit_idx",
                  "act_hits", "act_dmg_lo", "act_dmg_hi", "act_flags",
                  "act_mark_roll", "act_cost_paid", "act_committed",
                  "act_entry_done", "act_res_done", "act_sec_done"):
            self.assertEqual(s.u8(n), 0, f"{n} is not cleared at entry")
        for n in ("act_actor", "act_target", "act_react_src"):
            self.assertEqual(s.u8(n), support.CB_EMPTY,
                             f"{n} holds slot {s.u8(n)}; zero or any live "
                             f"index would name a real combatant")
        for i in range(support.CB_MAX):
            self.assertEqual(s.u8("act_tseq", i), support.CB_EMPTY,
                             "a target sequence entry is not consumed")

    def test_the_rng_is_seeded_non_zero(self):
        """A ZERO LFSR STATE IS A FIXED POINT.

        Every "random" outcome in the battle would be the same one, and a
        missing initializer would leave attribute data here -- usually
        non-zero, so the defect would hide until the one battle whose
        overlay happened to be zero.
        """
        s = self.s
        s.enter_battle()
        got = tuple(s.u8("rng_state", i) for i in range(4))
        self.assertEqual(got, support.CB_RNG_SEED,
                         f"rng_state is {got}, not the approved fixed seed")
        self.assertNotEqual(got, (0, 0, 0, 0))
        self.assertEqual(s.u8("rng_calls"), 0,
                         "a draw has already been made, so a mechanic exists")

    def test_the_presentation_group_starts_cleared(self):
        s = self.s
        s.enter_battle()
        for n in ("anm_stage", "anm_timer", "anm_kind", "anm_shake",
                  "q_pending", "q_which", "q_row", "q_stage", "q_cursor"):
            self.assertEqual(s.u8(n), 0, f"{n} is not cleared")
        for i in range(3):
            self.assertEqual(s.u8("dmg_show", i), 0)
        self.assertEqual(s.u8("anm_subject"), support.CB_EMPTY)
        self.assertEqual(s.u8("mark_draw"), support.CB_NO_MARK,
                         "mark_draw is not the no-mark sentinel; zero would "
                         "draw a mark over enemy 0")

    def test_every_combatant_is_displayed_idle(self):
        s = self.s
        s.enter_battle()
        for i in range(support.CB_MAX):
            self.assertEqual(s.u8("cb_vis_pose", i), 0,
                             f"slot {i} is displayed in pose "
                             f"{s.u8('cb_vis_pose', i)}, not IDLE_A")

    def test_the_whole_model_is_established_leaving_no_byte_unwritten(self):
        """THE COMPLETENESS CLAIM, by DIFFERENCE rather than by value.

        Poison the overlay with a pattern, enter a battle, and require that
        no byte of the model still holds the pattern. That catches a byte
        that belongs to no field and a field the initializer forgot, neither
        of which a per-field value check can see -- because a forgotten field
        holding a plausible value looks correct.

        **$5A IS CHOSEN BECAUSE IT IS NOT A DOCUMENTED INITIAL VALUE.** $00
        and $FF both are, so a byte left holding either would be
        indistinguishable from one correctly written. INSTRUMENTED.
        """
        self.poison_overlay(0x5A)
        self.s.enter_battle()
        left = [i for i, v in enumerate(self.model()) if v == 0x5A]
        self.assertEqual(
            left, [],
            f"{len(left)} model byte(s) still hold the poison pattern at "
            f"offsets {left[:16]}: initialization did not establish them")


class EmulatedCombatPoisonedOverlay(_Combat):
    """Interim review §2: initialization must not inspect the overlay.

    At battle entry the overlay holds exploration's attribute-streaming
    state. Nothing in `cb_initialize` may read a model byte before writing
    it -- not as a flag, not as an identity, not as provenance -- so the
    result must be byte-identical whatever was there. INSTRUMENTED.
    """

    #: **THE FIVE PATTERNS `overlay_probe.s` USES, AND THE REASON IS THE
    #: SAME.** A constant pattern cannot distinguish a byte that was written
    #: from one that already held that value, so the set spans both
    #: documented initial values and two that are neither.
    PATTERNS = (0x00, 0xFF, 0xAA, 0x55, 0x5A)

    def test_the_model_is_identical_whatever_the_overlay_held(self):
        ref = None
        for pat in self.PATTERNS:
            with self.subTest(pattern=f"${pat:02X}"):
                s = support.BattleSession()
                s.nes.run_frames(40)
                base = s.addr("bov_base")
                for i in range(support.BOV_SIZE):
                    s.nes.cpu_write(base + i, pat)
                s.enter_battle()
                cb = s.addr("cbv_base")
                got = [s.nes.cpu_read(cb + i)
                       for i in range(support.CBV_SIZE)]
                if ref is None:
                    ref = got
                    continue
                bad = [i for i in range(support.CBV_SIZE)
                       if got[i] != ref[i]]
                self.assertEqual(
                    bad, [],
                    f"with the overlay poisoned ${pat:02X} the model "
                    f"differs at offsets {bad[:16]}: initialization read "
                    f"something it wrote")

    def test_a_plausible_fake_combatant_does_not_survive_entry(self):
        """The sharpest form: poison with values that LOOK like a battle.

        A pattern of $00 or $FF is easy to notice. A `cb_flags` of
        LIVE|ENEMY|ALIVE with a plausible HP is what attribute data can
        easily be, and a comparison-based initializer would have preserved
        it.
        """
        s = self.s
        for i in range(support.CB_MAX):
            s.nes.cpu_write(s.addr("cb_id") + i, 2)
            s.nes.cpu_write(s.addr("cb_flags") + i,
                            support.CB_F_LIVE | support.CB_F_ENEMY
                            | support.CB_F_ALIVE)
            s.nes.cpu_write(s.addr("cb_hp_lo") + i, 7)
            s.nes.cpu_write(s.addr("cb_mark") + i, 1)
            s.nes.cpu_write(s.addr("cb_st_incap") + i, 3)
        s.enter_battle()
        want = support.formation_roster(s.u8("bt_sel") >> 4)
        for i in range(support.PTY_MAX):
            self.assertFalse(s.u8("cb_flags", i) & support.CB_F_ENEMY,
                             f"party slot {i} is still flagged an enemy")
        for i, d in enumerate(want):
            self.assertEqual(s.u8("cb_id", support.CB_ENEMY_BASE + i), d,
                             "an enemy slot kept the poisoned identity")
        for i in range(support.CB_MAX):
            self.assertEqual(s.u8("cb_mark", i), support.CB_NO_MARK)
            self.assertEqual(s.u8("cb_st_incap", i), 0)


class EmulatedCombatFormationReplacement(_Combat):
    """Interim review §1 and §3: the replacement path, case by case.

    **NOTHING IS COMPARED, SO NOTHING CAN BE PRESERVED BY MISTAKE.** The
    rejected design compared (definition id, slot presence) and reinitialized
    only what differed; two instances may share both and differ in every
    mutable field, so it would have carried a wounded creature forward under
    a fresh one's identity.
    """

    def wound_every_enemy(self):
        """INSTRUMENTED. Give each enemy slot state no mechanic can produce.

        M2-F.1 has no damage, statuses or marks, so a test that waited for a
        battle to wound an enemy would wait for ever and pass vacuously.
        """
        s = self.s
        for i in range(support.CB_ENEMY_MAX):
            slot = support.CB_ENEMY_BASE + i
            s.nes.cpu_write(s.addr("cb_hp_lo") + slot, 1)
            s.nes.cpu_write(s.addr("cb_hp_hi") + slot, 0)
            s.nes.cpu_write(s.addr("cb_mark") + slot, 2)
            s.nes.cpu_write(s.addr("cb_mark_meta") + slot, 9)
            s.nes.cpu_write(s.addr("cb_st_incap") + slot, 4)
            s.nes.cpu_write(s.addr("cb_st_blind") + slot, 7)
            s.nes.cpu_write(s.addr("cb_flags") + slot,
                            s.u8("cb_flags", slot) | support.CB_F_ACTED
                            | support.CB_F_DEFEND)
            s.nes.cpu_write(s.addr("cb_init") + slot, 200)
            s.nes.cpu_write(s.addr("cb_limit") + slot, 55)

    def assert_enemies_match_formation(self, form):
        s = self.s
        want = support.formation_roster(form)
        defs = support.enemy_definitions()
        for i, d in enumerate(want):
            slot = support.CB_ENEMY_BASE + i
            with self.subTest(slot=slot, definition=d):
                self.assertEqual(s.u8("cb_id", slot), d)
                if d == support.CB_EMPTY:
                    self.assertEqual(s.u8("cb_flags", slot), 0)
                    self.assertEqual(s.u8("cb_hp_lo", slot), 0)
                    self.assertEqual(s.u8("cb_hp_hi", slot), 0)
                else:
                    cmb = defs[d][1]
                    self.assertEqual(
                        s.u8("cb_hp_lo", slot)
                        | (s.u8("cb_hp_hi", slot) << 8), cmb["hp"],
                        "the instance did not come back at full HP")
                    self.assertTrue(s.u8("cb_flags", slot)
                                    & support.CB_F_ALIVE)
                self.assertEqual(s.u8("cb_mark", slot), support.CB_NO_MARK,
                                 "a stale mark survived the replacement")
                self.assertEqual(s.u8("cb_mark_meta", slot), 0)
                self.assertEqual(s.u8("cb_st_incap", slot), 0,
                                 "a stale status survived the replacement")
                self.assertEqual(s.u8("cb_st_blind", slot), 0)
                self.assertEqual(s.u8("cb_init", slot), 0)
                self.assertEqual(s.u8("cb_limit", slot), 0)
                self.assertFalse(s.u8("cb_flags", slot)
                                 & (support.CB_F_ACTED | support.CB_F_DEFEND),
                                 "a round bit survived the replacement")

    def test_a_depleted_instance_comes_back_at_full_health(self):
        s = self.s
        s.enter_battle()
        self.wound_every_enemy()
        self.select_formation_by_gesture()
        self.assert_enemies_match_formation(self.form())

    def test_every_formation_replaces_every_instance(self):
        """Walk the whole cycle, wounding before each change.

        The cycle returns to the starting formation, which is the SHARED
        DEFINITION IN THE SAME SLOT case at its strongest: the incoming
        formation is identical to one already seen.
        """
        s = self.s
        s.enter_battle()
        seen = set()
        for _ in range(len(self.res["formations"]) + 1):
            self.wound_every_enemy()
            self.select_formation_by_gesture()
            seen.add(self.form())
            self.assert_enemies_match_formation(self.form())
        self.assertGreaterEqual(
            len(seen), len(self.res["formations"]),
            f"only {len(seen)} formations were visited, so some were never "
            f"replaced and this test under-reports")

    def test_a_formation_that_repeats_a_definition_gets_independent_instances(self):
        """FOUR GRUBS is four instances of ONE definition.

        The slot index decides where each field is written, not the
        definition, so wounding one must not be visible in the others --
        which is what makes them instances rather than aliases.
        """
        s = self.s
        s.enter_battle()
        reps = [f for f, fo in enumerate(self.res["formations"])
                if len({m["enemy"] for m in fo["members"]}) <
                len(fo["members"])]
        self.assertTrue(reps,
                        "no authored formation repeats a definition, so this "
                        "test cannot discriminate -- it must not pass "
                        "silently")
        while self.form() != reps[0]:
            self.select_formation_by_gesture()
        base = support.CB_ENEMY_BASE
        s.nes.cpu_write(s.addr("cb_hp_lo") + base, 3)
        self.assertEqual(s.u8("cb_hp_lo", base), 3)
        for i in range(1, support.CB_ENEMY_MAX):
            if s.u8("cb_id", base + i) == support.CB_EMPTY:
                continue
            self.assertNotEqual(
                s.u8("cb_hp_lo", base + i), 3,
                f"slot {base + i} shares storage with slot {base}")

    def test_the_party_survives_a_formation_replacement(self):
        """The other half of the review §1 contract.

        **PRESERVED, NOT RE-DERIVED.** Re-deriving the party from `pty_*`
        would produce the same bytes today -- no mechanic writes a party
        `cb_*` field -- and would silently start losing mid-battle state the
        day M2-F.2 lands. So the party fields are compared BYTE FOR BYTE
        across the change, with one injected into them first so the
        comparison cannot be satisfied by both sides being the initial value.
        """
        s = self.s
        s.enter_battle()
        s.nes.cpu_write(s.addr("cb_hp_lo") + 0, 42)
        s.nes.cpu_write(s.addr("cb_st_blind") + 1, 6)
        s.nes.cpu_write(s.addr("cb_mark") + 2, 1)
        s.nes.cpu_write(s.addr("cb_limit") + 0, 99)
        before = [[s.u8(n, i) for n in support.CB_ARRAYS]
                  for i in range(support.PTY_MAX)]
        self.select_formation_by_gesture()
        after = [[s.u8(n, i) for n in support.CB_ARRAYS]
                 for i in range(support.PTY_MAX)]
        self.assertEqual(after, before,
                         "a formation replacement changed party combatant "
                         "state")
        self.assertEqual(s.u8("cb_hp_lo", 0), 42,
                         "the injected party value was not preserved, so "
                         "this test could have passed vacuously")

    def test_the_scene_scalars_survive_a_formation_replacement(self):
        """A formation change is not a new battle.

        The round counter, the turn cursor and the RNG belong to the BATTLE,
        not to the formation, so re-running `init_scalars` would silently
        reset the round and reseed the RNG mid-battle.
        """
        s = self.s
        s.enter_battle()
        s.nes.cpu_write(s.addr("cb_round"), 3)
        s.nes.cpu_write(s.addr("cb_turn"), 2)
        s.nes.cpu_write(s.addr("rng_calls"), 17)
        s.nes.cpu_write(s.addr("rng_state"), 0x11)
        self.select_formation_by_gesture()
        self.assertEqual(s.u8("cb_round"), 3, "the round counter was reset")
        self.assertEqual(s.u8("cb_turn"), 2, "the turn cursor was reset")
        self.assertEqual(s.u8("rng_calls"), 17, "the RNG was reseeded")
        self.assertEqual(s.u8("rng_state", 0), 0x11)

    def test_the_formation_signal_is_consumed(self):
        """A latch nothing clears would reinitialize on every later redraw.

        An environment change after a formation change would then wipe the
        enemies -- the one case the review requires preserve them.
        """
        s = self.s
        s.enter_battle()
        self.select_formation_by_gesture()
        self.assertFalse(s.u8("bt_flags") & support.BT_F_NEWFORM,
                         "BT_F_NEWFORM is still set after the replacement")


class EmulatedCombatEnvironmentPreservation(_Combat):
    """Interim review §1: an environment change preserves every field.

    The environment case writes NOTHING, which is the strongest form of
    "preserve": a version that rewrote the fields it believed unchanged would
    preserve them only as well as its belief.
    """

    def test_an_environment_change_preserves_every_combatant_field(self):
        s = self.s
        s.enter_battle()
        # Inject into EVERY slot, so the comparison cannot be satisfied by
        # both sides holding the initial value.
        for i in range(support.CB_MAX):
            s.nes.cpu_write(s.addr("cb_hp_lo") + i, 11 + i)
            s.nes.cpu_write(s.addr("cb_mark") + i, i & 3)
            s.nes.cpu_write(s.addr("cb_st_speed") + i, 5)
            s.nes.cpu_write(s.addr("cb_init") + i, 100 + i)
        before = [[s.u8(n, i) for n in support.CB_ARRAYS]
                  for i in range(support.CB_MAX)]
        was_env = s.u8("bt_sel") & 0x0F
        self.select_environment_by_gesture()
        self.assertNotEqual(s.u8("bt_sel") & 0x0F, was_env,
                            "the environment did not change, so this test "
                            "asserted nothing")
        after = [[s.u8(n, i) for n in support.CB_ARRAYS]
                 for i in range(support.CB_MAX)]
        self.assertEqual(after, before,
                         "an environment change altered combatant state")

    def test_an_environment_change_preserves_the_whole_model(self):
        """Not just the arrays: all 235 bytes.

        An environment change must not touch the action singletons, the
        guards, the RNG or the presentation group either, and reading the
        model by address catches a byte no field names.
        """
        s = self.s
        s.enter_battle()
        base = s.addr("cbv_base")
        for i in range(support.CBV_SIZE):
            s.nes.cpu_write(base + i, (i * 7 + 3) & 0xFF)
        before = [s.nes.cpu_read(base + i) for i in range(support.CBV_SIZE)]
        self.select_environment_by_gesture()
        after = [s.nes.cpu_read(base + i) for i in range(support.CBV_SIZE)]
        bad = [i for i in range(support.CBV_SIZE) if before[i] != after[i]]
        self.assertEqual(bad, [],
                         f"an environment change wrote model offsets "
                         f"{bad[:16]}")

    def test_an_environment_change_does_not_raise_the_formation_signal(self):
        s = self.s
        s.enter_battle()
        self.select_environment_by_gesture()
        self.assertFalse(s.u8("bt_flags") & support.BT_F_NEWFORM,
                         "SELECT raised the formation signal; the two "
                         "selectors would become indistinguishable")


class EmulatedCombatRepeatedEntry(_Combat):
    """Interim review §3: repeated entry with different prior contents.

    A battle leaves the model behind; exploration then reclaims those bytes
    at `load_scene` and rewrites them as attribute state. The next battle
    must not depend on either.
    """

    def test_a_second_battle_initializes_as_the_first_did(self):
        s = self.s
        s.enter_battle()
        first = [s.nes.cpu_read(s.addr("cbv_base") + i)
                 for i in range(support.CBV_SIZE)]
        # Leave the model in a state no entry produces, then exit.
        for i in range(support.CB_MAX):
            s.nes.cpu_write(s.addr("cb_hp_lo") + i, 0xC3)
            s.nes.cpu_write(s.addr("cb_mark") + i, 3)
        s.leave_battle()
        s.nes.run_frames(40)
        s.enter_battle()
        second = [s.nes.cpu_read(s.addr("cbv_base") + i)
                  for i in range(support.CBV_SIZE)]
        bad = [i for i in range(support.CBV_SIZE) if first[i] != second[i]]
        self.assertEqual(bad, [],
                         f"the second battle's model differs at offsets "
                         f"{bad[:16]}; initialization depends on what the "
                         f"previous battle left")

    def test_the_second_battle_really_happened(self):
        """"It survived two battles" passes just as well if one did not.

        The seventh vacuous shape found in this project was exactly this, in
        the party persistence test. So the phase is sampled on both sides.
        """
        s = self.s
        s.enter_battle()
        self.assertTrue(s.in_battle())
        s.leave_battle()
        self.assertFalse(s.in_battle(), "the first battle never ended")
        s.nes.run_frames(40)
        s.enter_battle()
        self.assertTrue(s.in_battle(), "the second battle never started")


class EmulatedCombatPartyPersistence(_Combat):
    """A15/A06: the initializer READS `pty_*` and must never WRITE it.

    **THIS IS THE ONE DIRECTION NOTHING ELSE CHECKED.**
    `EmulatedCombatInitialization` compares `cb_*` against `pty_*` and would
    pass just as well if the initializer had written the party arrays to
    match whatever it put in the model -- the comparison is symmetric. And
    `test_a_dispatch_changes_no_party_state` covers a dispatch, not an entry
    or a formation replacement.

    **MP IS THE SHARPEST CASE BECAUSE THE MODEL HAS NO MP FIELD AT ALL.**
    `cb_hp_lo`/`cb_hp_hi` exist and there is no `cb_mp_*`; §9 of
    `BATTLE_SCENE.md` records that as deliberate, since no mechanic spends MP
    yet. So `pty_mp_*` must come through a whole battle untouched, and a
    build that had started mirroring MP into the model would show up here as
    a changed persistent byte rather than as a new field nobody declared.
    """

    def snapshot(self):
        """-> {address: value} for every byte of every party array.

        The SET of party addresses, not the span they lie in: 022-C §8 put
        `pty_res` and `pty_lck` at the end of BSS, so a range would sweep in
        every `bt_*` byte and this test would fail on correct battle state.
        """
        s = self.s
        return {a: s.nes.cpu_read(a) for a in sorted(s.party_addresses())}

    def changed(self, before, after):
        s = self.s
        names = {}
        for n in support.PTY_ARRAYS:
            for i in range(support.PTY_MAX):
                names[s.addr(n) + i] = f"{n}[{i}]"
        return [f"{names.get(a, hex(a))}: {before[a]} -> {after[a]}"
                for a in before if before[a] != after[a]]

    def test_battle_entry_writes_no_persistent_party_byte(self):
        s = self.s
        before = self.snapshot()
        s.enter_battle()
        # The model must actually have been established, or an initializer
        # that did nothing at all would pass this trivially.
        self.assertNotEqual(s.u8("cb_id", 0), support.CB_EMPTY,
                            "slot 0 was not initialized, so this test "
                            "asserted nothing about an initializer that ran")
        diff = self.changed(before, self.snapshot())
        self.assertEqual(diff, [],
                         f"battle entry changed persistent party state: "
                         f"{diff}")

    def test_a_formation_replacement_writes_no_persistent_party_byte(self):
        s = self.s
        s.enter_battle()
        before = self.snapshot()
        was = s.u8("bt_sel") >> 4
        self.select_formation_by_gesture()
        self.assertNotEqual(s.u8("bt_sel") >> 4, was,
                            "the formation did not change")
        diff = self.changed(before, self.snapshot())
        self.assertEqual(diff, [],
                         f"a formation replacement changed persistent party "
                         f"state: {diff}")

    def test_a_whole_battle_writes_no_persistent_party_byte(self):
        """Entry, a formation change, an environment change, and the exit."""
        s = self.s
        before = self.snapshot()
        s.enter_battle()
        self.select_formation_by_gesture()
        self.select_environment_by_gesture()
        s.leave_battle()
        s.nes.run_frames(40)
        self.assertFalse(s.in_battle(), "the battle never ended")
        diff = self.changed(before, self.snapshot())
        self.assertEqual(diff, [],
                         f"a whole battle changed persistent party state: "
                         f"{diff}")

    def test_mp_is_untouched_and_the_model_has_no_mp_field(self):
        """The model declares HP and NOT MP, and that is checked both ways.

        A future mirror of MP into the model would be a new field outside the
        approved 235-byte ledger; asserting the ABSENCE of the symbol is what
        makes the persistent-byte check above mean "nothing mirrors MP"
        rather than merely "nothing changed this run".
        """
        s = self.s
        for name in ("cb_mp_lo", "cb_mp_hi", "cb_emp", "cb_mpmax_lo"):
            with self.subTest(symbol=name):
                self.assertNotIn(
                    name, s.sym,
                    f"{name} exists; the approved §6 ledger declares HP and "
                    f"no MP, so this is a field outside it")
        before = [s.u8(n, i) for n in ("pty_mp_lo", "pty_mp_hi",
                                       "pty_mpmax_lo", "pty_mpmax_hi")
                  for i in range(support.PTY_MAX)]
        self.assertTrue(any(before),
                        "every MP byte is zero before the battle, so an "
                        "unchanged comparison would prove nothing")
        s.enter_battle()
        self.select_formation_by_gesture()
        after = [s.u8(n, i) for n in ("pty_mp_lo", "pty_mp_hi",
                                      "pty_mpmax_lo", "pty_mpmax_hi")
                 for i in range(support.PTY_MAX)]
        self.assertEqual(after, before, "a battle changed persistent MP")


class EmulatedCombatSparseAndIncapacitated(_Combat):
    """A13/A16: the two initializer branches no reachable state exercises.

    **THE SHIPPED ROSTER OCCUPIES ALL FOUR PARTY SLOTS AND NOBODY IS AT ZERO
    HP**, so `init_party`'s `empty:` path and its `down:` path are both
    unreachable through gameplay. Reporting A13 and A16 as passed on the
    strength of tests that never enter either branch would be the vacuous
    shape this project has found nine times -- a test whose loop body does
    not run.

    So both are reached by INSTRUMENTED injection, and each test asserts the
    precondition it depends on before asserting the outcome.
    """

    def test_an_unoccupied_party_slot_becomes_an_empty_combatant(self):
        """A13. Not a SKIPPED slot: all twenty fields are written.

        An initializer that simply skipped an empty slot would leave
        exploration's attribute-streaming data in it, and `cb_flags` could
        then read as `LIVE` -- a combatant with no identity that a later
        population scan would count.
        """
        s = self.s
        # INSTRUMENTED: vacate slot 2 before the battle starts.
        s.nes.cpu_write(s.addr("pty_id") + 2, support.PTY_EMPTY)
        # And poison the slot's model bytes, so "written" is distinguishable
        # from "already zero".
        for n in support.CB_ARRAYS:
            s.nes.cpu_write(s.addr(n) + 2, 0x5A)
        self.assertEqual(s.u8("pty_id", 2), support.PTY_EMPTY,
                         "the slot was not vacated, so this test asserts "
                         "nothing about an empty one")
        s.enter_battle()

        self.assertEqual(s.u8("cb_id", 2), support.CB_EMPTY,
                         f"slot 2 holds id {s.u8('cb_id', 2)} for a vacated "
                         f"party member")
        self.assertEqual(s.u8("cb_flags", 2), 0,
                         "an empty slot is flagged; a population scan would "
                         "count it")
        for n in ("cb_hp_lo", "cb_hp_hi", "cb_eatk", "cb_edef", "cb_eagi",
                  "cb_emag", "cb_eres", "cb_elck", "cb_ai", "cb_init",
                  "cb_tie", "cb_st_incap", "cb_st_speed", "cb_st_pois_sil",
                  "cb_st_blind", "cb_mark_meta", "cb_limit"):
            with self.subTest(field=n):
                self.assertEqual(s.u8(n, 2), 0,
                                 f"{n} of the empty slot is "
                                 f"{s.u8(n, 2)}; 0x5A means it was never "
                                 f"written at all")
        self.assertEqual(s.u8("cb_mark", 2), support.CB_NO_MARK,
                         "cb_mark of the empty slot is not the sentinel")

    def test_the_occupied_slots_either_side_are_unaffected(self):
        """A13's other half: a hole does not disturb its neighbours.

        `party_count` is deliberately a routine and nothing may iterate on
        it, because a prefix bound would skip every occupied slot above a
        hole. `init_party` walks a literal count downward, so slot 3 must be
        correct with slot 2 empty.
        """
        s = self.s
        s.nes.cpu_write(s.addr("pty_id") + 2, support.PTY_EMPTY)
        s.enter_battle()
        for i in (0, 1, 3):
            with self.subTest(slot=i):
                self.assertNotEqual(
                    s.u8("cb_id", i), support.CB_EMPTY,
                    f"slot {i} is empty though its party member is "
                    f"occupied -- a hole at 2 skipped it")
                self.assertTrue(s.u8("cb_flags", i) & support.CB_F_LIVE)
                self.assertEqual(s.u8("cb_eatk", i), s.u8("pty_atk", i))

    def test_a_member_at_zero_hp_enters_incapacitated(self):
        """A16. LIVE but not ALIVE, which is the only answer that invents
        no healing rule.

        Exploration can reduce a member to zero and `party_put` accepts it,
        so a battle must be able to represent it. `CB_F_LIVE` says the slot
        holds someone; `CB_F_ALIVE` says they can act.
        """
        s = self.s
        s.nes.cpu_write(s.addr("pty_hp_lo") + 1, 0)
        s.nes.cpu_write(s.addr("pty_hp_hi") + 1, 0)
        self.assertEqual(s.u8("pty_hp_lo", 1) | s.u8("pty_hp_hi", 1), 0,
                         "the member was not reduced to zero HP")
        self.assertNotEqual(s.u8("pty_id", 1), support.PTY_EMPTY,
                           "the slot is unoccupied, so this tests the empty "
                           "branch rather than the KO branch")
        s.enter_battle()
        f = s.u8("cb_flags", 1)
        self.assertTrue(f & support.CB_F_LIVE,
                        f"flags are {f}: a member at zero HP is not LIVE, so "
                        f"the slot reads as holding nobody")
        self.assertFalse(f & support.CB_F_ALIVE,
                         f"flags are {f}: a member at zero HP is ALIVE")
        self.assertFalse(f & support.CB_F_ENEMY)
        # The identity and the statistics are still established.
        self.assertEqual(s.u8("cb_id", 1), s.u8("pty_id", 1))
        self.assertEqual(s.u8("cb_eatk", 1), s.u8("pty_atk", 1))

    def test_a_member_above_zero_hp_enters_alive(self):
        """The discriminating other side.

        Without it the KO test would pass on a build that never set
        `CB_F_ALIVE` for anyone.
        """
        s = self.s
        s.enter_battle()
        seen = 0
        for i in range(support.PTY_MAX):
            if s.u8("pty_id", i) == support.PTY_EMPTY:
                continue
            if s.u8("pty_hp_lo", i) | s.u8("pty_hp_hi", i):
                seen += 1
                self.assertTrue(
                    s.u8("cb_flags", i) & support.CB_F_ALIVE,
                    f"slot {i} has HP and is not ALIVE")
        self.assertGreater(seen, 0,
                           "no member had HP, so this asserted nothing")

    def test_an_enemy_slot_beyond_the_formation_is_empty(self):
        """A13 for the enemy half, which IS reachable: the WARDEN and
        COLOSSUS formations have one member each, so three slots are empty.
        """
        s = self.s
        s.enter_battle()
        singles = [i for i, f in enumerate(self.res["formations"])
                   if len(f["members"]) < support.CB_ENEMY_MAX]
        self.assertTrue(singles,
                        "every authored formation fills all four enemy "
                        "slots, so this test cannot discriminate")
        for _ in range(len(self.res["formations"]) + 1):
            if self.form() in singles:
                break
            self.select_formation_by_gesture()
        self.assertIn(self.form(), singles,
                      "could not reach a short formation")
        want = support.formation_roster(self.form())
        holes = 0
        for i, d in enumerate(want):
            slot = support.CB_ENEMY_BASE + i
            if d != support.CB_EMPTY:
                continue
            holes += 1
            self.assertEqual(s.u8("cb_id", slot), support.CB_EMPTY)
            self.assertEqual(s.u8("cb_flags", slot), 0)
            self.assertEqual(s.u8("cb_hp_lo", slot), 0)
            self.assertEqual(s.u8("cb_hp_hi", slot), 0)
            self.assertEqual(s.u8("cb_mark", slot), support.CB_NO_MARK)
        self.assertGreater(holes, 0, "the formation had no empty slot")
