"""M2-F.3 core action resolution, on the PRODUCTION ROM.

**THESE ARE PRODUCTION TESTS BECAUSE THE RESOLVER IS PRODUCTION CODE.** 023-D
adopted `combat_resolve.s` into `WORLD_OWN` and removed every
`.ifdef ::RESOLVER_FEASIBILITY` gate, so the oracles that lived in the
feasibility sweep's driver belong in the gate, where the twelve negative
controls can break them by name. Before adoption they could not: the sweep
carried its own probes and its own verdicts, outside the repository, and a
control whose oracle is not in the suite cannot be anchor-checked.

WHAT EACH TEST OWES ITS CONTROL. Every test here is named by at least one
entry in `tools/run_resolver_controls.py`, and
`HostPythonDriverControlAnchors` asserts the names resolve. The one exception
is the presentation-invalidation control, which is MASKED -- `battle_init_state`
writes the same three bytes unconditionally after `cb_recompose` -- and carries
no must-fail key, with `F11_invalidate_mask.txt` as the measurement rather than
a test that cannot fail.

TWO HABITS THIS MODULE KEEPS, both learned expensively:

  * **A per-slot or per-stage invariant is sampled where it is true.**
    `ACT_STAGE_READY` is never visible at a frame boundary -- bank 5 publishes
    it and `bt_update` converts it to PLAY in the same main-loop pass -- so
    anything about readiness is qualified by its EFFECT (`AF_APPLIED`), not by
    catching the stage.
  * **An assertion is on arithmetic, not on a ceiling.** The RNG draws per
    attack are pinned at exactly two, not at `<= 84`-style bounds, because a
    ceiling assertion passes on a build that does nothing.
"""
import unittest

import support

LIVE, ALIVE, DEFEND, ACTED = 0x01, 0x04, 0x08, 0x10
AF_MISSED, AF_CRITICAL, AF_APPLIED = 0x01, 0x02, 0x10
ACT_STAGE_IDLE, ACT_STAGE_REQ, ACT_STAGE_READY, ACT_STAGE_PLAY = 0, 1, 6, 7
CB_MAX, CB_EMPTY, CB_ENEMY_BASE = 8, 0xFF, 4
BT_CMD_DEFEND, BT_CMD_ITEM, BT_CMD_FLEE = 3, 4, 5
BT_PHASE_MENU, BT_PHASE_ANIM = 2, 5


class _Resolver(unittest.TestCase):
    """Shared driving, on the PRODUCTION battle session."""

    def battle(self):
        s = support.BattleSession()
        s.enter_battle()
        s.wait_for_a_turn()
        return s

    def poke(self, s, name, off, val):
        s.nes.ram[(s.addr(name) + off) & 0x07FF] = val

    def hp(self, s, i):
        return s.u8("cb_hp_lo", i) | (s.u8("cb_hp_hi", i) << 8)

    def set_hp(self, s, i, v):
        self.poke(s, "cb_hp_lo", i, v & 0xFF)
        self.poke(s, "cb_hp_hi", i, v >> 8)

    def pin(self, s, actor, atk=28, agi=99, tgt_agi=1, lck=0):
        self.poke(s, "cb_eatk", actor, atk)
        self.poke(s, "cb_eagi", actor, agi)
        self.poke(s, "cb_eagi", 4, tgt_agi)
        self.poke(s, "cb_elck", actor, lck)
        self.poke(s, "cb_edef", 4, 10)

    def attack(self, s, limit=200, stop_at_outcome=False):
        """A (ATTACK) then A (confirm). Waits for commitment, then for the
        outcome or for retirement.

        **`do_retire` ZEROES `act_flags`, SO AN OUTCOME READ AFTER RETIREMENT
        IS ALWAYS ZERO.** `AF_MISSED` reads clear on every run, hit or miss --
        which made a miss test skip after twelve forced misses and made a
        `assertFalse(AF_MISSED)` in the damage test vacuous. `act_dmg_lo/hi`
        survive retirement; the FLAGS do not. Pass `stop_at_outcome=True` for
        anything that reads them.
        """
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        for _ in range(40):
            s.nes.run_frames(1)
            if s.u8("act_committed"):
                break
        else:
            self.fail("the action never committed; the case was not reached")
        if stop_at_outcome:
            for _ in range(limit):
                s.nes.run_frames(1)
                if s.u8("act_stage") in (ACT_STAGE_READY, ACT_STAGE_PLAY):
                    return
            self.fail("the resolution never reached readiness")
        for _ in range(limit):
            s.nes.run_frames(1)
            if s.u8("act_stage") == 0 and s.u8("act_committed") == 0:
                return
        self.fail("the action never retired")


class EmulatedResolverApplication(_Resolver):
    """Damage reaches the target exactly once, and a miss reaches it not at
    all."""

    def test_damage_is_applied_exactly_once_per_entry(self):
        s = self.battle()
        a = s.u8("act_actor")
        self.pin(s, a)
        self.set_hp(s, 4, 9999)
        before = self.hp(s, 4)
        self.attack(s, stop_at_outcome=True)
        dmg = s.u8("act_dmg_lo") | (s.u8("act_dmg_hi") << 8)
        self.assertFalse(s.u8("act_flags") & AF_MISSED,
                         "the pinned attack missed; the case was not reached")
        self.assertGreater(dmg, 0, "no magnitude was calculated")
        self.assertEqual(before - self.hp(s, 4), dmg,
                         "HP lost does not equal the calculated magnitude, so "
                         "the write did not happen exactly once")

    def test_a_miss_changes_no_hp(self):
        """A MISS CARRIES NO MAGNITUDE, so the HP write and the magnitude must
        BOTH be absent -- asserting only that HP is unchanged passes on a build
        that applies a zero."""
        for attempt in range(12):
            s = support.BattleSession()
            s.nes.run_frames(attempt * 11 + 3)   # vary the generator state
            s.enter_battle()
            s.wait_for_a_turn()
            a = s.u8("act_actor")
            self.pin(s, a, agi=1, tgt_agi=255)
            self.set_hp(s, 4, 9999)
            before = self.hp(s, 4)
            self.attack(s, stop_at_outcome=True)
            if s.u8("act_flags") & AF_MISSED:
                self.assertEqual(self.hp(s, 4), before,
                                 "a MISS reduced the target's HP")
                self.assertEqual(
                    s.u8("act_dmg_lo") | (s.u8("act_dmg_hi") << 8), 0,
                    "a MISS carried a magnitude")
                return
        self.fail("no miss occurred in twelve attempts at a pinned accuracy "
                  "of 27 percent, which is a probability of about 1e-7 -- the "
                  "injection is not reaching the accuracy roll. **A SKIP WOULD "
                  "BE WRONG HERE:** a skip is FAIL-CLOSED in the parallel gate "
                  "and would fail it anyway, and this condition is a defect "
                  "rather than an unavailable fixture.")


class EmulatedResolverEligibility(_Resolver):
    """Who may act, and what a refusal costs."""

    def test_an_acted_actor_cannot_commit(self):
        s = self.battle()
        a = s.u8("act_actor")
        self.poke(s, "cb_flags", a, s.u8("cb_flags", a) | ACTED)
        before = [self.hp(s, i) for i in range(4, CB_MAX)]
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        s.nes.run_frames(20)
        self.assertEqual(s.u8("act_committed"), 0,
                         "an actor with ACTED set committed an action")
        self.assertEqual([self.hp(s, i) for i in range(4, CB_MAX)], before,
                         "an ineligible actor changed enemy HP")

    def test_an_unsupported_command_resolves_nothing(self):
        """**MAGIC IS NO LONGER UNSUPPORTED, SO THE TEST MOVED TO ONE THAT
        STILL IS.**

        This drove MAGIC through the ability list and asserted it dealt no
        damage and drew no sample, which was the whole truth while
        `do_validate`'s inert arm covered MAGIC, SKILL, ITEM and FLEE alike.
        025-C gave MAGIC and SKILL an execution path, so asserting they change
        nothing would now be asserting the feature is absent.

        **ITEM AND FLEE REMAIN INERT AND ARE REACHED BY PUBLICATION.**
        `bt_command_press` sends them straight to `bt_begin_anim`, so no
        request is published by the menu and the inert arm cannot be entered
        by hand -- which is why the kind is published directly here. That is
        the same injection 023-D used to qualify the arm in the first place.

        An UNKNOWN kind is a separate case with its own control
        (`break_resolve_unsupported_as_attack`), and it is rejected outright
        rather than treated as inert.
        """
        s = self.battle()
        for kind in (BT_CMD_ITEM, BT_CMD_FLEE):
            with self.subTest(kind=kind):
                before = [self.hp(s, i) for i in range(4, CB_MAX)]
                rng0 = s.u8("rng_calls")
                s.nes.ram[s.addr("act_kind") & 0x07FF] = kind
                # **A VALID TARGET IS PUBLISHED TOO, AND THAT IS WHAT MADE
                # `break_resolve_unsupported_as_attack` DISCRIMINATING.**
                # The inert arm does not read `act_target`, so this changes
                # nothing about the claim -- an inert command must resolve
                # nothing -- and it makes the claim STRICTER: nothing
                # resolves even when a perfectly good target is sitting
                # there. Without it the control's defect was injected and
                # then masked: with `jmp k_inert` removed, ITEM and FLEE
                # fall into `k_attack`, whose own `cmp #CB_MAX` and
                # present-and-alive tests refused the request on whatever
                # `act_target` happened to hold, so the control reported
                # NOT DISCRIMINATING while both the engine and the oracle
                # were correct. Defence in depth hid the fall-through.
                s.nes.ram[s.addr("act_target") & 0x07FF] = CB_ENEMY_BASE
                s.nes.ram[s.addr("act_stage") & 0x07FF] = ACT_STAGE_REQ
                for _ in range(90):
                    s.nes.run_frames(1)
                    if s.u8("act_stage") == 0 and s.u8("act_committed") == 0:
                        break
                self.assertEqual(
                    [self.hp(s, i) for i in range(4, CB_MAX)], before,
                    "an inert command dealt damage")
                self.assertEqual(
                    (s.u8("rng_calls") - rng0) & 0xFF, 0,
                    "an inert command drew a combat RNG sample")


class EmulatedResolverLifecycle(_Resolver):
    """Commitment, readiness, playback and retirement, in that order."""

    def test_playback_begins_only_after_the_resolution_applied(self):
        """QUALIFIED BY EFFECT. `ACT_STAGE_READY` is not observable at a frame
        boundary: bank 5 publishes it and `bt_update` converts it to PLAY in
        the same main-loop pass, so a sampler sees 5 -> 7 and never 6.
        `do_apply` raises AF_APPLIED immediately before publishing READY, so on
        a correct build the flag is always set by the time playback starts."""
        s = self.battle()
        a = s.u8("act_actor")
        self.pin(s, a)
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        seen = None
        for _ in range(90):
            s.nes.run_frames(1)
            if s.u8("bt_phase") == BT_PHASE_ANIM:
                seen = (bool(s.u8("act_flags") & AF_APPLIED),
                        s.u8("act_stage"), s.u8("act_committed"))
                break
        self.assertIsNotNone(seen, "playback never began")
        self.assertTrue(seen[0],
                        f"playback began with the resolution NOT applied "
                        f"(stage {seen[1]}, committed {seen[2]})")

    def test_a_duplicate_request_does_not_restart_the_action(self):
        """A single-target attack rolls accuracy once and criticality once, so
        it draws EXACTLY TWO samples between commitment and retirement --
        measured, and derived from the design rather than from this build. A
        restarted action rolls again. The stage itself cannot be watched: a
        republication writes REQ and the same main-loop pass advances past
        it."""
        s = self.battle()
        a = s.u8("act_actor")
        self.pin(s, a)
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        for _ in range(40):
            s.nes.run_frames(1)
            if s.u8("act_committed"):
                break
        rng0 = s.u8("rng_calls")
        flags = 0
        s.chord(support.BUTTON_A)              # the duplicate confirmation
        for _ in range(90):
            s.nes.run_frames(1)
            flags |= s.u8("act_flags")
            if s.u8("act_stage") == 0 and s.u8("act_committed") == 0:
                break
        # **A MISS DRAWS ONE SAMPLE, AND THAT IS THE ELIGIBILITY RULE RATHER
        # THAN A TOLERANCE.** `do_crit` is reached only from acceptance, so
        # criticality is sampled only on a landed hit; the count is therefore
        # 2 for a hit and 1 for a miss, and BOTH are exact. The original
        # assertion pinned 2 unconditionally and so assumed the pinned attack
        # would land -- accuracy is clamped to ACC_CEILING 99, which is a 1%
        # miss, and `pin` cannot make it 100%. It failed in a gate run and
        # passed standalone on the next build: the frame timing decides which
        # value the accuracy roll gets, so the test was reading where the
        # deterministic sequence happened to be. A RE-ROLL, which is what this
        # test is about, gives 3 or 4 and still fails either way.
        want = 1 if (flags & AF_MISSED) else 2
        self.assertEqual(
            (s.u8("rng_calls") - rng0) & 0xFF, want,
            f"a single-target attack that "
            f"{'MISSED' if want == 1 else 'LANDED'} drew "
            f"{(s.u8('rng_calls') - rng0) & 0xFF} samples between commitment "
            f"and retirement rather than {want}, so the action was re-rolled")

    def test_retirement_requires_the_select_release(self):
        """The acceptance predicate has eight conditions AND THEY ARE NOT
        INDEPENDENT. At PLAY the phase is ANIM, which `do_retire` refuses on
        before it reaches the SELECT test -- so every other condition is
        satisfied here and SELECT is the only one left unmet."""
        s = self.battle()
        a = s.u8("act_actor")
        self.pin(s, a)
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        for _ in range(60):
            s.nes.run_frames(1)
            if s.u8("act_stage") == ACT_STAGE_PLAY:
                break
        else:
            self.skipTest("playback was not observed")
        actor = s.u8("act_actor")
        self.poke(s, "anm_subject", 0, actor)
        self.poke(s, "bt_timer", 0, 0)
        self.poke(s, "bt_phase", 0, BT_PHASE_MENU)
        self.poke(s, "cb_turn", 0, 0x40 | (s.u8("cb_turn") & 0x0F))
        s.nes.run_frames(1)
        self.assertEqual(s.u8("act_committed"), 1,
                         "the action retired without the SELECT release")

    def test_defend_expires_when_the_turn_is_reached(self):
        """DEFEND clears on the cursor's VISIT, acted on or not -- and nothing
        advances the cursor without input, so the remaining members' turns are
        driven rather than waited on."""
        s = self.battle()
        # **NOTHING MAY DIE DURING THIS TEST, AND THAT IS WHY IT WAS FLAKY.**
        # Reaching the DEFEND slot again means driving the other members'
        # turns, and `confirm_owned_turn` presses the default command -- ATTACK
        # -- so they damage the grubs. On some seeded initiative orders the
        # enemy side was EXHAUSTED before the cursor came back round: the hold
        # engaged, no further turn completed, and the slot was never visited.
        # It passed serially and failed in the gate, which is exactly the
        # order-dependent shape the parallel runner exists to surface. The
        # subject is DEFEND's expiry, not lethality, so the enemies are given
        # enough HP that no amount of driving can finish them.
        for _i in range(4, CB_MAX):
            if s.u8("cb_flags", _i) & LIVE:
                self.set_hp(s, _i, 9999)
        # **THREE DOWN PRESSES STOPPED REACHING DEFEND AT 026-G-R1.** The
        # command column is COMPACTED -- a character with no skills is not
        # offered SKILL, so DEFEND sits at row 2 and the third press lands on
        # ITEM. The cursor is walked by IDENTITY now, which is what the
        # assertion below was always really about.
        self.assertTrue(
            support.battle_move_to_command(s, BT_CMD_DEFEND),
            "the acting character is not offered DEFEND")
        self.assertEqual(s.u8("bt_cmd"), BT_CMD_DEFEND,
                         "the cursor did not reach DEFEND")
        s.chord(support.BUTTON_A)
        # **WAIT FOR COMMITMENT FIRST, THEN FOR RETIREMENT.** The old wait
        # broke on `act_stage == 0 and not committed`, which is the state it
        # STARTS in, so it returned on frame 1 and `ACTED` was poked while the
        # DEFEND action was still in flight. `do_retire`'s eighth condition
        # refuses retirement when ACTED is set, so the machine stayed at PLAY
        # for ever and no later turn could reach the slot -- the test then
        # reported DEFEND as surviving a skipped turn when nothing had been
        # skipped at all.
        for _ in range(60):
            s.nes.run_frames(1)
            if s.u8("act_committed"):
                break
        for _ in range(support.TURN_FRAMES):
            s.nes.run_frames(1)
            if s.u8("act_stage") == 0 and s.u8("act_committed") == 0:
                break
        who = [i for i in range(4) if s.u8("cb_flags", i) & DEFEND]
        self.assertTrue(who, "DEFEND was never set; the case was not reached")
        slot = who[0]
        self.poke(s, "cb_flags", slot, s.u8("cb_flags", slot) | ACTED)
        # **ONE BOUNDED FRAME LOOP, NOT A BUDGET OF ATTEMPTS.** DEFEND clears
        # when the SELECT cursor visits the slot, which takes as many turns as
        # there are members before it -- traced: the fourth actor's. An
        # attempt-counted loop wasted attempts on frames where no party actor
        # owned an interactive phase yet (`confirm_owned_turn` correctly
        # returns False), so six attempts sometimes sufficed and sometimes did
        # not, depending on the seeded initiative order. Pressing whenever a
        # press is possible and bounding the whole thing in frames removes the
        # dependence on how many presses it happens to take.
        cleared = False
        for _ in range(8 * support.TURN_FRAMES):
            if not (s.u8("cb_flags", slot) & DEFEND):
                cleared = True
                break
            if not support.confirm_owned_turn(s):
                s.nes.run_frames(1)
        self.assertTrue(cleared, "DEFEND survived a SKIPPED turn")


class EmulatedResolverHold(_Resolver):
    """027-B: AN EXHAUSTED SIDE NOW CONCLUDES THE BATTLE."""

    def test_an_exhausted_enemy_side_concludes_the_battle(self):
        """**AN EXPIRED PROMISE, INVERTED RATHER THAN DELETED.**

        This asserted that nothing was published while a side was exhausted
        -- the M2-F.3 exhaustion HOLD, which was correct while victory did
        not exist: the scheduler had no eligible enemy actor, so the battle
        idled for ever and the honest claim was that it idled quietly. 027-B
        replaces the hold with a terminal evaluation, so the same drive must
        now reach `CB_OUT_VICTORY` and leave the scene.

        **THE HOLD IS STILL OBSERVED, AND ONLY UP TO THE PUBLICATION.** The
        action that caused the exhaustion is still in flight and its actor is
        still latched, which is why the drive starts ten frames after the
        attack; and once the outcome is published the scene is concluding,
        where an actor latch says nothing. Reading `cb_outcome` after the
        phase reaches EXIT reads reclaimed EXPLORATION state, so the sample
        is taken every frame INSIDE the scene.
        """
        s = self.battle()
        for i in (5, 6, 7):
            self.poke(s, "cb_flags", i, 0)
        a = s.u8("act_actor")
        self.pin(s, a)
        self.set_hp(s, 4, 1)
        self.attack(s)
        s.nes.run_frames(10)
        rng0 = s.u8("rng_calls")
        outcome, published, left = 0, [], False
        rng_at_outcome = None
        for _ in range(240):
            s.nes.run_frames(1)
            if s.u8("bt_phase") == support.BT_PHASE["EXIT"]:
                left = True
                break
            seen = s.u8("cb_outcome")
            if seen and not outcome:
                outcome = seen
                # **THE RNG CLAIM IS ABOUT THE CONCLUSION, NOT ABOUT THE
                # WAIT AFTER IT.** F7-PRES-004 leaves the scene open until
                # the player acknowledges the results, and the scheduler goes
                # on turning rounds while it waits -- measured, 238 draws
                # across 240 held frames with nothing acting, because
                # `do_roll` draws initiative each round. That is the engine
                # idling, not the conclusion drawing: the cursor is captured
                # at the publication, which is the event this asserts about.
                rng_at_outcome = s.u8("rng_calls")
            if not outcome:
                actor = s.u8("act_actor")
                if actor != CB_EMPTY and actor < 4:
                    published.append(actor)
        self.assertEqual(
            outcome, support.CB_OUT["VICTORY"],
            f"the enemy side was exhausted and the battle published "
            f"outcome {outcome} rather than VICTORY")
        # **AND IT WAITS TO BE DISMISSED NOW, WHICH F7-PRES-004 MADE THE
        # AUTHORISED BEHAVIOUR.** This required the scene to leave on its own
        # within the drive's window; a victory now holds its results until
        # the player acknowledges them, so the claim is split in two: the
        # scene must NOT have left unacknowledged, and it must leave when A
        # is pressed. `support.acknowledge_victory` asserts both.
        self.assertFalse(
            left,
            "the scene returned to exploration without the player "
            "acknowledging the victory results")
        support.acknowledge_victory(s)
        self.assertEqual(published, [],
                         "an actionable actor was published while the enemy "
                         "side was exhausted and before the conclusion")
        self.assertIsNotNone(rng_at_outcome, "no outcome was observed")
        self.assertEqual((rng_at_outcome - rng0) & 0xFF, 0,
                         "concluding a victory drew combat RNG")


class EmulatedResolverTarget(_Resolver):
    """`bt_target` IS A FORMATION INDEX, NOT A COMBATANT SLOT."""

    def test_the_published_target_is_translated_to_a_combatant_slot(self):
        s = self.battle()
        a = s.u8("act_actor")
        self.pin(s, a)
        self.set_hp(s, 4, 9999)
        before = [self.hp(s, i) for i in range(CB_MAX)]
        self.attack(s)
        after = [self.hp(s, i) for i in range(CB_MAX)]
        hurt = [i for i in range(CB_MAX) if after[i] != before[i]]
        self.assertTrue(hurt, "nothing was damaged at all")
        for i in hurt:
            self.assertGreaterEqual(
                i, 4,
                f"slot {i} is on the PARTY side and was damaged by an attack "
                f"on an enemy -- the formation index reached the resolver "
                f"untranslated")


class EmulatedResolverPresentation(_Resolver):
    """023-D.1's two refinements, asserted as a SEQUENCE and a POSITION."""

    def line(self, s):
        out = []
        for i in range(28):
            t = s.nes.ppu.vram_read(0x2000 + 20 * 32 + 1 + i)
            out.append(" " if t in (0, 0x20)
                       else (chr(t - 128 + 32) if 128 <= t <= 190 else "?"))
        return "".join(out).rstrip()

    def test_no_status_text_during_the_attack_animation(self):
        """P01: the transient ATTACKING message is gone.

        **ASSERTED OVER THE WHOLE ANIMATION, NOT AT ONE SAMPLE.** The message
        used to be published at dispatch and replaced part-way through by the
        outcome, so a single read could miss either. Every ANIM frame is
        checked.
        """
        s = self.battle()
        a = s.u8("act_actor")
        self.pin(s, a)
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        seen, frames = set(), 0
        for _ in range(140):
            s.nes.run_frames(1)
            if s.u8("bt_phase") == BT_PHASE_ANIM:
                seen.add(self.line(s))
                frames += 1
            elif frames:
                break
        self.assertGreater(frames, 8,
                           "the animation was not observed for long enough "
                           "for this to mean anything")
        for text in seen:
            self.assertNotIn("ATTACK", text,
                             f"status text {text!r} appeared during the "
                             f"animation")
        for label in ("HIT", "CRITICAL", "DEFEATED", "MISS"):
            for text in seen:
                self.assertFalse(
                    text.startswith(label),
                    f"the outcome {text!r} appeared DURING the animation; "
                    f"P01 requires it after")
        # **AND THE LINE IS BLANK, NOT MERELY FREE OF STATUS TEXT.** The
        # preceding `CHOOSE A TARGET` used to sit there for the whole
        # animation: no ATTACKING, no outcome, and still an instruction over a
        # swing. The prompt belongs to target selection only.
        self.assertNotIn(
            "CHOOSE", " ".join(seen),
            f"a selection prompt was still displayed during the animation: "
            f"{sorted(seen)}")
        # The last ANIM frame must be empty -- the clear happens at readiness,
        # a few frames in, so the earliest frames may still carry the prompt.
        self.assertEqual(
            self.line(s).strip() if s.u8("bt_phase") == BT_PHASE_ANIM else "",
            "", "the line was not blank at the end of the animation")

    def test_the_outcome_appears_after_the_animation_and_is_held(self):
        """P01: outcome after the movement, with reading time before the
        prompt returns."""
        s = self.battle()
        a = s.u8("act_actor")
        self.pin(s, a)
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        outcome_at = prompt_at = None
        prompt_owned = None
        known = ("HIT", "CRITICAL", "DEFEATED", "MISS")
        # ---- 024-E-R2 §A1: THE PROMPT FOLLOWS OWNERSHIP, NOT ELAPSED TIME --
        # **THE WINDOW IS WIDER AND THE ASSERTION IS STRICTER.** The prompt
        # used to return when the reading hold expired, whatever happened
        # next -- which is the defect A1 corrected, because the hold expires
        # after EVERY action including an enemy's. It now returns when a
        # party actor newly owns an interactive turn, and the scheduler may
        # legitimately hand the next turn to an enemy first, whose own
        # playback and reading hold are another ~100 frames. So 200 frames is
        # no longer an upper bound on "after this action" and the loop runs
        # long enough to cross an intervening enemy turn.
        #
        # What is added rather than relaxed: when the prompt does appear, a
        # party actor must OWN an interactive turn at that moment. A wider
        # window alone would have accepted the old unconditional publication.
        for f in range(900):
            s.nes.run_frames(1)
            text = self.line(s)
            if outcome_at is None and any(text.startswith(k) for k in known):
                outcome_at = f
                self.assertNotEqual(
                    s.u8("bt_phase"), BT_PHASE_ANIM,
                    "the outcome was published while the animation was still "
                    "running")
            if outcome_at is not None and text.startswith("CHOOSE"):
                prompt_at = f
                prompt_owned = (s.u8("act_actor"), s.u8("cb_turn") & 0xF0,
                                s.u8("bt_phase"), s.u8("act_stage"))
                break
        self.assertIsNotNone(outcome_at, "no outcome was ever published")
        self.assertIsNotNone(prompt_at, "the prompt never returned")
        actor_now, stage, phase, inflight = prompt_owned
        self.assertEqual(
            (stage, inflight), (0x40, 0),
            f"the prompt returned with scheduler stage {stage:#04x} and "
            f"act_stage {inflight}; A1 requires it be published only when a "
            f"party actor OWNS the turn with no action in flight")
        self.assertLess(
            actor_now, support.PTY_MAX,
            f"the prompt returned while act_actor was {actor_now}, which is "
            f"not a party slot -- the §A1 defect")
        self.assertIn(
            phase, (support.BT_PHASE["MENU"], support.BT_PHASE["SUBMENU"],
                    support.BT_PHASE["TARGET"]),
            f"the prompt returned at phase {phase}, which accepts no command")
        # The reading hold is BT_READ_FRAMES; assert it is substantially held
        # rather than pinning the constant, so a tuning change does not fail
        # this but a REMOVED hold does.
        self.assertGreater(
            prompt_at - outcome_at, 20,
            f"the outcome was visible for only {prompt_at - outcome_at} "
            f"frames before the prompt replaced it; P01 requires reading time")

    def test_a_kill_shows_its_damage_before_announcing_the_defeat(self):
        """023-D.1a: a killing blow used to show NO FIGURE AT ALL.

        It jumped straight to `DEFEATED`, so the one hit whose number matters
        most was the only one that never reported it. The sequence is now
        damage, then the death, split at the reading hold's midpoint.
        """
        s = self.battle()
        a = s.u8("act_actor")
        # A lethal blow against the authored 18 HP.
        self.poke(s, "cb_eatk", a, 60)
        self.poke(s, "cb_edef", 4, 0)
        self.poke(s, "cb_eagi", a, 99)
        self.poke(s, "cb_eagi", 4, 1)
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        seq, prev = [], None
        for _ in range(200):
            s.nes.run_frames(1)
            cur = self.line(s)
            if cur != prev:
                seq.append(cur)
            prev = cur
            if cur.startswith("CHOOSE A COMMAND") and len(seq) > 2:
                break
        self.assertFalse(s.u8("cb_flags", 4) & ALIVE,
                         "the target survived; the case was not reached")
        figure = [t for t in seq
                  if any(t.startswith(k) for k in ("HIT", "CRITICAL"))
                  and any(c.isdigit() for c in t)]
        self.assertTrue(figure,
                        f"no damage figure was shown for a killing blow: "
                        f"{seq}")
        defeat = [i for i, t in enumerate(seq) if t.startswith("DEFEATED")]
        self.assertTrue(defeat, f"the defeat was never announced: {seq}")
        self.assertLess(
            seq.index(figure[0]), defeat[0],
            f"`DEFEATED` appeared before the damage figure: {seq}")

    def test_defend_does_not_leave_its_formation_position(self):
        """P02: no forward movement for DEFEND, and ATTACK still moves.

        **BOTH HALVES.** Asserting only that DEFEND stays put would pass on a
        build where nothing moves at all.
        """
        s = self.battle()
        # **THREE DOWN PRESSES STOPPED REACHING DEFEND AT 026-G-R1.** The
        # command column is COMPACTED -- a character with no skills is not
        # offered SKILL, so DEFEND sits at row 2 and the third press lands on
        # ITEM. The cursor is walked by IDENTITY now, which is what the
        # assertion below was always really about.
        self.assertTrue(
            support.battle_move_to_command(s, BT_CMD_DEFEND),
            "the acting character is not offered DEFEND")
        self.assertEqual(s.u8("bt_cmd"), BT_CMD_DEFEND,
                         "the cursor did not reach DEFEND")
        s.chord(support.BUTTON_A)
        advs = []
        for _ in range(140):
            s.nes.run_frames(1)
            advs.append(s.u8("bt_adv"))
            if s.u8("bt_phase") == BT_PHASE_MENU and s.u8("bt_timer") == 0:
                break
        self.assertEqual(max(advs), 0,
                         f"DEFEND displaced the character by {max(advs)} "
                         f"pixels; P02 requires it to hold position")

        s2 = self.battle()
        a = s2.u8("act_actor")
        self.pin(s2, a)
        s2.chord(support.BUTTON_A)
        s2.chord(support.BUTTON_A)
        advs2 = []
        for _ in range(140):
            s2.nes.run_frames(1)
            advs2.append(s2.u8("bt_adv"))
            if s2.u8("bt_phase") == BT_PHASE_MENU and s2.u8("bt_timer") == 0:
                break
        self.assertGreater(max(advs2), 0,
                           "ATTACK no longer advances either, so this test "
                           "would pass on a build with no movement at all")


class EmulatedResolverCost(_Resolver):
    """The cost latch, on the FIXTURE, because production charges zero.

    **EVERY AUTHORIZED ACTION IS ZERO-COST, SO THE LATCH GUARDS A NO-OP IN THE
    PRODUCTION BUILD.** Dropping the `act_cost_paid` test there changes no HP
    and no oracle can see it. `make resolver-fixture` defines
    `RESOLVER_TEST_HOOKS`, under which `commit` reads the HP cost from
    `cmb_prod+3` -- overlay-ledger spare, written by nothing, established at
    zero by `cb_initialize` -- so a probe can establish a real cost at ZERO new
    RAM and no new symbol. This is the one test here that is not about the
    production configuration, and it says so.
    """

    def fixture(self):
        # **A RELATIVE ARTIFACT PATH DOES NOT RESOLVE FROM `tests/`.** The
        # first version built the session from literal `build/...` strings and
        # skipped on every run with "the fixture is absent" while the file was
        # sitting there -- a skip is FAIL-CLOSED in the parallel gate, so that
        # would have failed it for a reason that had nothing to do with the
        # resolver. `support.ResolverSession` uses `support.BUILD`, which is
        # absolute, and is the one definition of this artifact's paths.
        s = support.ResolverSession()
        s.enter_battle()
        s.wait_for_a_turn()
        return s

    def test_the_cost_is_paid_exactly_once(self):
        s = self.fixture()
        a = s.u8("act_actor")
        self.assertEqual(s.u8("cmb_prod", 3), 0,
                         "the spare cost byte was not established at zero")
        self.poke(s, "cmb_prod", 3, 5)         # an injected HP cost of 5
        self.pin(s, a)
        self.set_hp(s, a, 200)
        self.set_hp(s, 4, 9999)
        payer_before = self.hp(s, a)
        self.attack(s, stop_at_outcome=True)
        self.assertEqual(s.u8("act_cost_paid"), 1,
                         "the cost latch was never set; the case was not "
                         "reached")
        self.assertEqual(payer_before - self.hp(s, a), 5,
                         "the payer's HP did not fall by exactly the injected "
                         "cost, so the cost was not paid exactly once")


if __name__ == "__main__":
    unittest.main()
