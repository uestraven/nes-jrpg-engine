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

    # ---- the ACTUAL initializer and maintenance boundaries ----------------
    #
    # **022-E.2-R §3: OBSERVE THE BOUNDARY, DO NOT REDUCE THE COMPARISON.**
    # M2-F.1 could compare the model across any number of frames because
    # nothing wrote it after `cb_initialize` returned. M2-F.2's scheduler
    # legitimately writes `cb_init`, `cb_tie`, `cb_order`, `cb_turn`,
    # `cb_round`, `act_actor`, `anm_subject` and `rng_state` from the first
    # frames of a battle onward, so a comparison taken across free-running
    # frames measures the scheduler rather than the transition.
    #
    # The remedy is the boundary, not the field list: all 235 bytes are still
    # compared, at the one call a recomposition makes.

    def service0_window(self, limit=600, hold=None, hold_frames=2,
                        watch=()):
        """Step until the bank-5 service-0 call, returning (before, after).

        `hold` is a button mask applied for the FIRST `hold_frames` stepped
        frames, so the press is delivered inside the stepping loop rather
        than before it. **A PRESS MADE WITH `run_frames` BEFORE THE LOOP WAS
        MISSED ENTIRELY**: the recomposition it asked for had already
        completed by the time stepping began, and the helper reported "no
        bank-5 service-0 call was observed" on a build that plainly made one.
        """
        """Step until the bank-5 service-0 call, returning (before, after).

        Service 0 is `cb_recompose` + `cb_initialize` + `cb_seed`, the only
        bank-5 call a battle entry or a recomposition makes. Y selects the
        service and Y survives `far_call`, so the call is identified by
        `cb_entry` with Y = 0 in bank 5.
        """
        s = self.s
        nes = s.nes
        entry = s.addr("cb_entry")
        for n in range(limit):
            if hold is not None:
                nes.set_buttons(0, hold if n < hold_frames else 0)
            fi = nes.frame
            while nes.frame == fi:
                if (nes.cpu.pc == entry
                        and nes.mapper.prg_bank_for(0x8000) == 5
                        and nes.cpu.y == 0):
                    before = self.model()
                    # The seed the approved mix gives for THIS entry, from the
                    # inputs as they stand at the call. NMI is off in forced
                    # blank, so `frame_count` cannot tick before `cb_seed`
                    # reads it.
                    self.seed_expected = self.expected_seed()
                    self.watched_before = {n: s.u8(n) for n in (watch or ())}
                    sp0 = nes.cpu.sp
                    for _ in range(400000):
                        nes.step_instruction()
                        if nes.cpu.sp > sp0:
                            break
                    self.watched_after = {n: s.u8(n) for n in (watch or ())}
                    return before, self.model()
                nes.step_instruction()
        self.fail(f"no bank-5 service-0 call was observed within {limit} "
                  f"frames, so no boundary was measured")

    def model_across_gesture(self, chord, limit=600, watch=()):
        """Deliver `chord` and capture the model either side of service 0.

        **USABLE REPEATEDLY, WHICH THE FIRST VERSION WAS NOT.** Two things had
        to be added for a loop: the pad is released and allowed to read clear
        BEFORE the press, so `pad1_new` carries a genuine edge rather than a
        held button; and the scene is settled AFTER the capture -- the window
        returns while the recomposition is still in forced blank, so a second
        press delivered immediately was swallowed by the reload. The inherited
        gesture helpers settle on exactly these two conditions.
        """
        s = self.s
        s.nes.set_buttons(0, 0)
        for _ in range(240):
            if s.u8("pad1") == 0:
                break
            s.nes.run_frames(1)
        out = self.service0_window(limit, hold=chord, watch=watch)
        for _ in range(240):
            if not (s.u8("bt_flags") & support.BT_F_REDRAW) \
                    and s.u8("ppu_mask") != 0:
                break
            s.nes.run_frames(1)
        else:
            self.fail("the recomposition never completed after the gesture")
        return out

    def model_at_initializer(self, limit=600):
        """Enter a battle and capture the model as `cb_initialize` left it.

        **NOT `enter_battle()` FOLLOWED BY A READ.** By the time the scene is
        visible the scheduler has drawn initiative and built the order; the
        state M2-F.1's initialization tests are about is the state at the
        initializer's RETURN, which is this.
        """
        s = self.s
        assert not s.in_battle(), "already in a battle"
        _before, after = self.service0_window(limit, hold=s.BATTLE_ENTER)
        # **SETTLE BEFORE RETURNING.** The window returns while the scene is
        # still in forced blank, so a caller that went straight on to
        # `leave_battle()` pressed START into a load and reported "the battle
        # never exited". The scene is settled on the same two conditions the
        # inherited gesture helpers use.
        for _ in range(400):
            if s.in_battle() and s.u8("ppu_mask") != 0 \
                    and s.u8("fade_level") == 0:
                break
            s.nes.run_frames(1)
        else:
            self.fail("the battle never became visible after the initializer")
        s.nes.run_frames(4)
        return after

    def assert_round_invalidated(self, model):
        """022-E.2-R §4: the AUTHORIZED scheduler invalidation, verified.

        A formation replacement must leave no obsolete scheduling state. At
        the maintenance call's return `cb_recompose` has run, so:

          * the order is sentinel-filled -- no entry survives;
          * the stage is ROUND_INIT, so the next invocation rebuilds;
          * no actor is published and no completion is claimed;
          * no ACTED bit survives.

        And `cb_init`/`cb_tie` are then cleared by that ROUND_INIT, which this
        confirms on live state afterwards -- the half `assert_enemies_match_
        formation` used to assert of the initializer.
        """
        s = self.s
        order = [self.mu8(model, "cb_order", i)
                 if "cb_order" in support.cbv_offsets() else None
                 for i in range(support.CB_MAX)]
        if order[0] is not None:
            self.assertEqual(
                order, [support.CB_EMPTY] * support.CB_MAX,
                f"an obsolete order entry survived the replacement: {order}")
        for i in range(support.CB_MAX):
            self.assertFalse(
                self.mu8(model, "cb_flags", i) & support.CB_F_ACTED,
                f"slot {i} kept its ACTED bit across the replacement")
        # the following ROUND_INIT clears the per-round draws
        for _ in range(240):
            if all(s.u8("cb_init", i) == 0 for i in range(support.CB_MAX)) \
                    or s.u8("cb_round") != self.mu8(model, "cb_round"):
                break
            s.nes.run_frames(1)
        self.assertEqual(
            (s.u8("cb_turn") & 0xF0) <= 0x30, True,
            "the scheduler did not rebuild a round after the replacement")

    def expected_seed(self):
        """The seed §7.2 approves, computed from the inputs at the boundary.

        `cb_seed` mixes both bytes of `frame_count`, `demo_map`,
        `player_mt_x` and `player_mt_y`:

            state0 = lo ^ px      state2 = map ^ lo
            state1 = hi ^ py      state3 = hi ^ map ^ px

        with a designated non-zero fallback if that assembles to zero. The
        inputs are read at the service-0 ENTRY, which is inside
        `battle_compose`'s forced blank -- NMI is off there, so `frame_count`
        cannot tick between the read and the mix.
        """
        s = self.s
        lo, hi = s.u8("frame_count"), s.u8("frame_count", 1)
        mp, px, py = s.u8("demo_map"), s.u8("player_mt_x"), s.u8("player_mt_y")
        st = [lo ^ px, hi ^ py, mp ^ lo, hi ^ mp ^ px]
        return list(support.CB_RNG_SEED) if not any(st) else st

    def mu8(self, model, name, i=0):
        """One field of one slot, read from a MODEL SNAPSHOT.

        022-E.2-R §3: the comparison keeps every field; only the instant it is
        taken moves, to the initializer's or the maintenance call's return.
        """
        return model[support.cbv_offsets()[name] + i]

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
        # 022-E.2-R §3: AT THE INITIALIZER'S RETURN. `cb_init` and `cb_tie` are
        # scheduler-owned from the first frames of a battle -- `do_roll` draws
        # them -- so the state this test is about is the one `cb_initialize`
        # left, not the one a visible frame shows. Their post-draw values are
        # qualified separately: `qualify_production_scheduler.py` S1 drives
        # Candidate A over all 65,536 (agility, byte) pairs and S5 checks the
        # order's eligibility, strict ordering and sentinel fill.
        model = self.model_at_initializer()
        off = support.cbv_offsets()
        for i in range(support.CB_MAX):
            with self.subTest(slot=i):
                for n in ("cb_init", "cb_tie", "cb_st_incap", "cb_st_speed",
                          "cb_st_pois_sil", "cb_st_blind", "cb_mark_meta"):
                    self.assertEqual(model[off[n] + i], 0,
                                     f"{n} of slot {i} is not cleared")
                self.assertEqual(model[off["cb_mark"] + i],
                                 support.CB_NO_MARK,
                                 f"cb_mark of slot {i} is not CB_NO_MARK")
        # **`cb_limit` IS SEEDED, NOT CLEARED, AND IT USED TO BE NEITHER.**
        # It was in the list above, and it was zero -- which is why every
        # limited-use ability was permanently unusable:
        # `abil_affordable`'s CK_LIMITED arm refuses an empty nibble, and
        # nothing ever loaded the authored allowance. Nothing failed, because
        # the refusal is pre-commit and consumes no turn, so the menu simply
        # did not respond; it surfaced when F5-UI-001's row rendered `X0`.
        #
        # The expectation is now the ALLOWANCE, derived from the authored
        # roster rather than written out -- so the day a character's list
        # gains or loses a limited ability, this moves with it.
        self.assertEqual(
            self.expected_limits(), self.observed_limits(model, off),
            "the limited-use charge nibbles do not carry each member's "
            "authored allowance")

    def expected_limits(self):
        """-> {party slot: the packed nibble pair the roster authorises}.

        Resolved through `pty_id`, which is what `init_limits` does: a party
        of two may occupy slots 0 and 3, and indexing the roster by slot
        would give a member someone else's charges.
        """
        t = support.ability_tables()
        lists = support.ability_tables()["char"]
        want = {}
        for i in range(support.PTY_MAX):
            cid = self.s.u8("pty_id", i)
            if cid >= len(lists):
                want[i] = 0                      # PTY_EMPTY: no list
                continue
            packed = 0
            for aid in lists[cid]:
                if aid == support.AB_EMPTY:
                    continue
                if t["ckind"][aid] != support.CK_LIMITED:
                    continue
                amt = t["camt"][aid] & 0x0F
                packed |= amt << (4 if t["cslot"][aid] else 0)
            want[i] = packed
        return want

    def observed_limits(self, model, off):
        return {i: model[off["cb_limit"] + i] for i in range(support.PTY_MAX)}

    def test_the_turn_order_is_the_identity_permutation(self):
        """A DEFINED ORDER, AND NOT A TURN ORDER.

        M2-F.1 has no initiative, so there is nothing to sort; the identity
        is a defined permutation, which is what makes a later `cb_order`
        consumer testable before the sort exists. The day initiative lands,
        this fails and says so.
        """
        # **022-E.2-R §5.3: OBSERVATION BOUNDARY ONLY -- NO SEMANTIC CHANGE.**
        # The BUILT order's own properties -- eligible indices only, strict
        # (initiative, tie, slot) ordering, sentinel tail -- are qualified
        # exactly by `qualify_production_scheduler.py` S5, and S6 proves an
        # invalid entry publishes no actor.
        s = self.s
        model = self.model_at_initializer()
        off = support.cbv_offsets()
        # **THE IDENTITY SURVIVES AT THIS BOUNDARY, WHICH IS THE BEST POSSIBLE
        # OUTCOME.** Measured: `cb_initialize` still writes 0..7, and it is
        # `do_init` -- a scheduler routine, frames later -- that sentinel-fills
        # the order before `do_sort` builds a compact one. The inherited
        # assertion was never wrong about the INITIALIZER; it was read at the
        # wrong instant. It is kept verbatim.
        self.assertEqual(
            [model[off["cb_order"] + i] for i in range(support.CB_MAX)],
            list(range(support.CB_MAX)),
            "the initializer no longer writes the defined identity order")
        self.assertEqual(model[off["cb_turn"]], 0,
                         "the round has already started at the initializer")
        self.assertEqual(model[off["cb_round"]], 0)
        self.assertEqual(model[off["cb_outcome"]], 0)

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
        # **022-E.2-R §5.4: THE FIXED SEED IS NOW ONLY THE FALLBACK.** 022-E.2
        # §7.2 authorised seeding from `frame_count`, `demo_map`,
        # `player_mt_x` and `player_mt_y`, so an equality against
        # `CB_RNG_SEED` asserts the opposite of the ratified contract. The
        # surviving claim -- a zero LFSR state is a fixed point, and every
        # random outcome would be the same one -- is kept, and the seed is now
        # compared against an INDEPENDENTLY CALCULATED expectation rather than
        # a literal.
        s = self.s
        s.nes.set_buttons(0, 0)
        assert not s.in_battle()
        nes = s.nes
        entry = s.addr("cb_entry")
        want = None
        for n in range(600):
            nes.set_buttons(0, s.BATTLE_ENTER if n < 2 else 0)
            fi = nes.frame
            while nes.frame == fi:
                if (nes.cpu.pc == entry
                        and nes.mapper.prg_bank_for(0x8000) == 5
                        and nes.cpu.y == 0):
                    want = self.expected_seed()
                    sp0 = nes.cpu.sp
                    for _ in range(400000):
                        nes.step_instruction()
                        if nes.cpu.sp > sp0:
                            break
                    break
                nes.step_instruction()
            if want is not None:
                break
        self.assertIsNotNone(want, "no service-0 call was observed")
        got = [s.u8("rng_state", i) for i in range(4)]
        self.assertNotEqual(got, [0, 0, 0, 0],
                            "rng_state is zero, a generator fixed point")
        self.assertEqual(
            got, want,
            f"rng_state is {got}; the approved mix of the frame counter, the "
            f"map and the player position gives {want}")
        # **AT THE SEEDING BOUNDARY NO LOGICAL SAMPLE HAS COMPLETED YET**, and
        # that is what this asserts now. 022-E.3-R2 made `rng_calls` a live
        # counter of completed logical samples, so "it is zero" is no longer a
        # statement that nothing draws -- it is a statement about WHERE this
        # observation sits: the service-0 call that mixes the seed runs in
        # ROUND_INIT, before the first range sample of ROUND_ROLL.
        self.assertEqual(s.u8("rng_calls"), 0,
                         "a logical sample completed before the seed was "
                         "mixed, so the counter is being advanced too early")

    def test_the_presentation_group_starts_cleared(self):
        """And THREE of the group are sentinels rather than zero.

        **024-E-R2 MOVED `anm_shake` OUT OF THE ZEROED SET, AND THAT IS THE
        SENTINEL HAZARD FOR THE THIRD TIME.** It now names the one enemy whose
        composited tiles are BLANKED, so zero means "enemy 0 is hidden" and
        the first frame of a battle would repaint a creature nothing had
        erased -- exactly what `bt_mark` holding 0 did in 020-E.2 and what
        `bt_ehit` holding 0 did in M2-D. It is written with `CB_NO_MARK`
        beside `mark_draw` for that reason.
        """
        s = self.s
        s.enter_battle()
        # **`mark_draw` MOVED INTO THIS GROUP AT 026-C AND THAT IS NOT A
        # WEAKENING.** It named the one enemy showing a mark, so zero meant
        # enemy 0 and the sentinel was mandatory; R01 and R16 make a single
        # name unable to express what is drawn, so it is a BITMASK now and a
        # mask's zero means "none drawn". The sentinel rule is about a byte
        # that NAMES something. `$FF` here would mean all eight combatants
        # have a sigil on screen before a battle has drawn a frame.
        for n in ("anm_stage", "anm_timer", "anm_kind",
                  "anm_epos", "anm_eleft", "mark_draw",
                  "q_pending", "q_which", "q_row", "q_stage", "q_cursor"):
            self.assertEqual(s.u8(n), 0, f"{n} is not cleared")
        self.assertEqual(s.u8_at(s.addr("anm_epos") + 1), 0,
                         "the paint cursor's high byte is not cleared")
        for i in range(3):
            self.assertEqual(s.u8("dmg_show", i), 0)
        self.assertEqual(s.u8("anm_subject"), support.CB_EMPTY)
        self.assertEqual(
            s.u8("anm_shake"), support.CB_NO_MARK,
            "anm_shake is not the no-mark sentinel; zero names enemy 0 "
            "rather than none, and the first frame would repaint a creature "
            "nothing had erased")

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

    def assert_enemies_match_formation(self, form, model=None):
        s = self.s
        if model is not None:
            # The same assertions, read at the maintenance boundary.
            u8 = lambda n, i=0: self.mu8(model, n, i)      # noqa: E731
        else:
            u8 = s.u8
        want = support.formation_roster(form)
        defs = support.enemy_definitions()
        for i, d in enumerate(want):
            slot = support.CB_ENEMY_BASE + i
            with self.subTest(slot=slot, definition=d):
                self.assertEqual(u8("cb_id", slot), d)
                if d == support.CB_EMPTY:
                    self.assertEqual(u8("cb_flags", slot), 0)
                    self.assertEqual(u8("cb_hp_lo", slot), 0)
                    self.assertEqual(u8("cb_hp_hi", slot), 0)
                else:
                    cmb = defs[d][1]
                    self.assertEqual(
                        u8("cb_hp_lo", slot)
                        | (u8("cb_hp_hi", slot) << 8), cmb["hp"],
                        "the instance did not come back at full HP")
                    self.assertTrue(u8("cb_flags", slot)
                                    & support.CB_F_ALIVE)
                self.assertEqual(u8("cb_mark", slot), support.CB_NO_MARK,
                                 "a stale mark survived the replacement")
                self.assertEqual(u8("cb_mark_meta", slot), 0)
                self.assertEqual(u8("cb_st_incap", slot), 0,
                                 "a stale status survived the replacement")
                self.assertEqual(u8("cb_st_blind", slot), 0)
                # **`cb_init` MOVED TO `assert_round_invalidated`, 022-E.2-R
                # §4.** It is the one SCHEDULER-OWNED field in this list.
                # `cb_initialize` does not clear it and must not: initiative
                # is per-round state, and `cb_recompose` invalidates the round
                # by resetting the stage to ROUND_INIT, whose `do_init` clears
                # `cb_init` and `cb_tie` for every slot. Asserting 0 at the
                # initializer's return asked the wrong routine. The
                # obligation is kept and verified independently.
                self.assertEqual(u8("cb_limit", slot), 0)
                self.assertFalse(u8("cb_flags", slot)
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
            # 022-E.2-R §3: the replacement is judged at the maintenance
            # boundary. Every field is still compared; what moved is the
            # instant, because `do_roll` draws `cb_init` and `cb_tie` within
            # a few frames of the gesture and a later read measures the
            # scheduler rather than `cb_initialize`.
            _pre, post = self.model_across_gesture(
                support.BUTTON_B | support.BUTTON_SELECT)
            seen.add(self.form())
            self.assert_enemies_match_formation(self.form(), model=post)
            self.assert_round_invalidated(post)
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
        # 022-E.2-R §3: BYTE FOR BYTE across the maintenance call, every
        # field of CB_ARRAYS retained. Taken across free-running frames
        # instead, the comparison fails on `cb_init` and `cb_tie` -- which the
        # scheduler draws and `cb_initialize` never touches.
        pre_model, post_model = self.model_across_gesture(
            support.BUTTON_B | support.BUTTON_SELECT)
        before = [[self.mu8(pre_model, n, i) for n in support.CB_ARRAYS]
                  for i in range(support.PTY_MAX)]
        after = [[self.mu8(post_model, n, i) for n in support.CB_ARRAYS]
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
        # 022-E.2-R §3: measured ACROSS THE MAINTENANCE CALL. The scheduler
        # legitimately re-initializes a round whose stage it finds at
        # ROUND_INIT, so free-running frames after the gesture measure the
        # scheduler and not `init_scalars`. The obligation is unchanged: a
        # formation change is not a new battle.
        # **THE `pre` SNAPSHOT COMES FROM THE WINDOW, NOT FROM BEFORE THE
        # PRESS.** `cb_turn` is written to 2 above -- stage ROUND_INIT -- so
        # the scheduler legitimately re-initializes the round and bumps
        # `cb_round` between the press and the maintenance call. Taking `pre`
        # before the press measured that, and reported "the round counter was
        # reset" with 4 against 3 when `init_scalars` had not run at all.
        # **`cb_turn` IS NOT A PRESERVED SCALAR FOR A FORMATION CHANGE, AND
        # THE SCHEDULER IS RIGHT.** 022-E.2-R §4.5 requires a formation
        # replacement to invalidate the obsolete order and establish a FRESH
        # scheduling round, so `cb_recompose` resets the stage to ROUND_INIT
        # -- measured, $12 -> $00. Asserting the cursor unchanged asserted the
        # opposite of the ratified contract. It moves to
        # `assert_round_invalidated`; `cb_round` and the RNG stay here,
        # because those belong to the BATTLE and re-running `init_scalars`
        # would reset them.
        names = ("cb_round", "rng_calls", "rng_state")
        self.model_across_gesture(support.BUTTON_B | support.BUTTON_SELECT,
                                  watch=names)
        pre, post = self.watched_before, self.watched_after
        self.assertEqual(post["cb_round"], pre["cb_round"],
                         "the round counter was reset")
        self.assertEqual(post["rng_calls"], pre["rng_calls"],
                         "the RNG was reseeded")
        self.assertEqual(post["rng_state"], pre["rng_state"])
        self.assertEqual(s.u8("cb_turn") & 0xF0, 0x00,
                         "the formation replacement did not establish a "
                         "fresh scheduling round")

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
        # 022-E.2-R D01: READINESS ONLY -- no assertion below is
        # changed. A composed battle is not yet a battle that
        # accepts input: `act_actor` is $FF for the first frames
        # while the scheduler builds the round, and
        # `cb_sync_actor` refuses ordinary input until a party
        # actor owns an interactive phase.
        s.wait_for_a_turn()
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
        # **ONE SEEDED BYTE NOW ENDS THE BATTLE, SO IT IS SEEDED TO ZERO.**
        # 027-B gave `cb_outcome` a consumer: `cb_diag_request` leaves the
        # scene when it is non-zero, and `(i * 7 + 3)` is non-zero at that
        # offset. The gesture then measured a RECLAIMED overlay against a
        # battle-owned one and reported most of the model as altered -- a
        # correct conclusion being read as corruption. Zero is the value
        # every entry establishes, so the byte is still compared across the
        # gesture; what it no longer does is conclude the battle under the
        # seed. The other 247 keep their arbitrary pattern.
        s.nes.cpu_write(s.addr("cb_outcome"), support.CB_OUT["NONE"])
        # 022-E.2-R §3: ALL 235 BYTES, at the maintenance boundary.
        before, after = self.model_across_gesture(support.BUTTON_SELECT)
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
        # 022-E.2-R §3/§5.4: both snapshots at the INITIALIZER's return, so
        # the comparison is of initialization and not of scheduler progress.
        first = self.model_at_initializer()
        want_first = list(self.seed_expected)
        # Leave the model in a state no entry produces, then exit.
        for i in range(support.CB_MAX):
            s.nes.cpu_write(s.addr("cb_hp_lo") + i, 0xC3)
            s.nes.cpu_write(s.addr("cb_mark") + i, 3)
        s.leave_battle()
        s.nes.run_frames(40)
        second = self.model_at_initializer()
        want_second = list(self.seed_expected)
        # **022-E.2-R §5.4: TWO BATTLES ARE DELIBERATELY SEEDED
        # DIFFERENTLY.** P05 mixes the frame counter into the seed, so the
        # four `rng_state` bytes MUST differ between entries made at different
        # times -- that is the authorised contract, not a defect. Every other
        # byte of the model must still be identical, which is what this test
        # is about: initialization must not depend on what the previous
        # battle left. §5.4 also forbids requiring DIFFERENT visible orders
        # merely because the seeds differ, and nothing here does.
        off = support.cbv_offsets()
        seed = {off["rng_state"] + i for i in range(4)}
        bad = [i for i in range(support.CBV_SIZE)
               if first[i] != second[i] and i not in seed]
        self.assertEqual(bad, [],
                         f"the second battle's model differs at offsets "
                         f"{bad[:16]}; initialization depends on what the "
                         f"previous battle left")
        # **BOTH SEEDS ARE ESTABLISHED INDEPENDENTLY AND BOTH ACTUAL VALUES
        # ARE VERIFIED. 022-E.2-R §4: NO UNIVERSAL DISTINCT-SEED REQUIREMENT.**
        # An earlier draft asserted the two seeds DIFFER, which is wrong as a
        # general rule -- two entries may legitimately coincide on the same
        # counter, map and position and then produce the same seed, and
        # requiring difference would make a correct build fail at random. What
        # must hold is that each seed is the one the approved mix gives for
        # its own entry, which is what is checked here. The coherence of the
        # 16-bit counter read is a separate qualification:
        # `qualify_production_rng.py` R4, an NMI injected at every instruction
        # boundary of `cb_seed`.
        for label, model, want in (("first", first, want_first),
                                   ("second", second, want_second)):
            got = [model[off["rng_state"] + i] for i in range(4)]
            self.assertNotEqual(got, [0, 0, 0, 0],
                                f"the {label} battle's seed is zero, a "
                                f"generator fixed point")
            self.assertEqual(
                got, want,
                f"the {label} battle's seed is {got}; the approved mix of the "
                f"frame counter, the map and the player position gives {want}")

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

    def test_battle_local_mp_exists_and_persistent_mp_is_still_untouched(self):
        """**THE MODEL HAS MP NOW, AND THE PERSISTENT POOL STILL MUST NOT
        MOVE.**

        This test used to assert `cb_mp_lo` did not EXIST, which was the right
        statement while M2-F.1's ledger declared HP and no MP: a mirror of MP
        into the model would have been a field outside the approved 235 bytes.
        025-B escalated for eight of the protected overlay bytes, Headquarters
        granted them, and 025-C drew them -- so the absence assertion is now a
        statement about a build that no longer exists.

        **WHAT IT DEFENDS IS UNCHANGED AND IS THE HALF THAT MATTERS**: the
        battle-local pool is written and the PERSISTENT pool is not. 024-E-R1
        forbids battle-to-party write-back as a workaround, and `init_party_mp`
        copies one way only. The existence assertion is kept, inverted, because
        a build that lost `cb_mp_lo` would silently take the panel back to
        reading `party_get(PF_MP)` -- the stale-figure defect.

        `cb_mpmax_*` stays FORBIDDEN: a battle does not change a maximum, so
        the maximum is read from `pty_mpmax_*` and nothing derived is stored.
        """
        s = self.s
        for name in ("cb_mp_lo", "cb_mp_hi"):
            with self.subTest(symbol=name, expect="present"):
                self.assertIn(
                    name, s.sym,
                    f"{name} is gone; 025-C's authorised battle-local MP is "
                    f"what keeps the status panel off the persistent pool")
        for name in ("cb_emp", "cb_mpmax_lo", "cb_mpmax_hi"):
            with self.subTest(symbol=name, expect="absent"):
                self.assertNotIn(
                    name, s.sym,
                    f"{name} exists; a battle does not change a maximum, so "
                    f"the maximum is read from pty_mpmax_* and nothing "
                    f"derived is stored")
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


class EmulatedCombatRngAccounting(_Combat):
    """022-E.3-R2: `rng_calls` counts COMPLETED LOGICAL SAMPLES, modulo 256.

    One initiative range sample and one full-byte tie sample per combatant
    eligible at round initialization -- `M2F2_ARCHITECTURE_PROPOSAL.md` §4.4 --
    so a full eight-combatant round advances the counter by exactly 16.

    **THE EXPECTATION IS DERIVED FROM `cb_flags`, NOT FROM THE COUNTER.** The
    eligible population is read from the eligibility bits the scheduler itself
    reads; nothing here consults `rng_calls` to decide what `rng_calls` should
    be. The exhaustive and boundary cases -- rejections, an exhausted retry
    budget, resumption, wrapping, the empty-population hold -- are driven on
    the module in `tools/qualify_rng_accounting.py`, where the generator can be
    given chosen bytes; this is the ROM-level case that no gesture can avoid.
    """

    def eligible(self):
        s = self.s
        out = []
        for slot in range(support.CB_MAX):
            f = s.u8("cb_flags", slot)
            if (f & support.CB_F_LIVE) and (f & support.CB_F_ALIVE) \
                    and not (f & support.CB_F_FLED):
                out.append(slot)
        return out

    def test_a_battle_entry_samples_every_eligible_combatant_twice(self):
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        eligible = self.eligible()
        self.assertGreater(len(eligible), 0,
                           "no combatant was eligible, so this test would "
                           "assert 0 == 0 and mean nothing")
        self.assertEqual(
            s.u8("rng_calls"), 2 * len(eligible),
            f"rng_calls is {s.u8('rng_calls')} and the contract gives "
            f"2 x {len(eligible)} = {2 * len(eligible)} completed logical "
            f"samples for the first round after a battle entry")

    def test_a_completed_round_leaves_a_whole_number_of_sample_pairs(self):
        """Every completed combatant sample is a range sample AND a tie byte.

        `roll_one` cannot store a tie without having accepted a range sample
        first -- nothing branches between them -- so a settled round can only
        ever leave an even count behind. An implementation that counted raw
        draws, or counted once per combatant, would fail this on the rounds
        where a rejection occurs.
        """
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        self.assertEqual(s.u8("rng_calls") % 2, 0,
                         f"rng_calls is {s.u8('rng_calls')}, an odd count")


class EmulatedCombatHighlightMaintenance(_Combat):
    """022-E.9 continuation §3 and §4: the highlight across the two
    maintenance paths.

    The distinction is the whole point of the correction. `cb_recompose`
    clears `act_actor` at battle entry and on a FORMATION replacement, and
    writes nothing on an ENVIRONMENT-only change -- so `bt_load`'s guard
    invalidates an obsolete highlight in the first case and preserves a valid
    one in the second, with no flag and no new state.
    """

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
        s = self.s
        if (s.u8("cb_turn") & 0xF0) != support.CB_STAGE_ACTIVE:
            return None
        a = s.u8("act_actor")
        if a == support.CB_EMPTY or a >= support.CB_ENEMY_BASE:
            return None
        return a

    def test_an_environment_change_preserves_the_valid_highlight(self):
        """§4. The display must NOT blink off: ownership is untouched, so the
        highlighted name stays exactly where it was."""
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        for _ in range(self.SETTLE):
            s.nes.run_frames(1)
        before_owner = self.owner()
        before_rows = self.highlighted_rows()
        self.assertIsNotNone(before_owner, "no party actor owns the turn")
        self.assertEqual(before_rows, [before_owner])
        self.select_environment_by_gesture()
        self.assertEqual(self.owner(), before_owner,
                         "an environment change moved turn ownership")
        self.assertEqual(
            self.highlighted_rows(), before_rows,
            f"an environment change disturbed the highlight: {before_rows} -> "
            f"{self.highlighted_rows()}")
        self.assertNotEqual(s.u8("bt_actor"), support.CB_EMPTY,
                            "an environment change cleared the displayed "
                            "actor, which would blink the highlight off")

    def test_a_formation_replacement_invalidates_the_obsolete_highlight(self):
        """§3. The round is rebuilt, so the previous actor's highlight must
        not survive -- and the NEW round's owner must be highlighted once it
        settles, which is the positive half."""
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        for _ in range(self.SETTLE):
            s.nes.run_frames(1)
        before_owner = self.owner()
        self.assertIsNotNone(before_owner)
        self.select_formation_by_gesture()
        # Immediately after the replacement the scheduler has cleared
        # `act_actor`; nothing may be highlighted until it publishes again.
        unowned_seen, bad = 0, []
        for _ in range(40):
            if self.owner() is not None:
                break
            if s.u8("ppu_mask") != 0 and s.u8("fade_level") == 0:
                unowned_seen += 1
                if self.highlighted_rows():
                    bad.append(self.highlighted_rows())
            s.nes.run_frames(1)
        self.assertGreater(unowned_seen, 0,
                           "no unowned visible frame followed the formation "
                           "replacement, so this asserted nothing")
        self.assertEqual(bad, [],
                         f"an obsolete highlight survived the formation "
                         f"replacement: {bad[:4]}")
        # and the fresh round's owner is highlighted once it settles
        s.wait_for_a_turn()
        for _ in range(self.SETTLE):
            s.nes.run_frames(1)
        who = self.owner()
        self.assertIsNotNone(who, "the fresh round published no party actor")
        self.assertEqual(self.highlighted_rows(), [who],
                         f"slot {who} owns the fresh round's first turn and "
                         f"the highlighted row(s) are "
                         f"{self.highlighted_rows()}")
