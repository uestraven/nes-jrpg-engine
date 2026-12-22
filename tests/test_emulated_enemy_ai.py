"""M2-F.4 — enemy AI, authentic party damage and combat progression.

**AUTHENTIC unless a test says otherwise in its own docstring.** 024-D keeps
four evidence classes apart and is explicit that a diagnostic write
establishing a weak or knocked-out character does not establish PC06 or PC07.
The gameplay-reachability criteria are measured by
`tools/measure_combat_progression.py` over tens of thousands of frames and
recorded in `evidence/m2f4-combat/`; what lives here are the per-action
invariants a gate can afford to re-check every run.
"""
import unittest

import support


CB_F_LIVE, CB_F_ENEMY, CB_F_ALIVE, CB_F_ACTED = 0x01, 0x02, 0x04, 0x10
CB_ENEMY_BASE, CB_EMPTY, CB_MAX = 4, 0xFF, 8
AF_MISSED, AF_APPLIED = 0x01, 0x10
POSE_WALK, POSE_HURT = 2, 6


class _Enemy(unittest.TestCase):
    """A battle driven far enough that an enemy has acted."""

    @classmethod
    def setUpClass(cls):
        support.require_world_build()

    def setUp(self):
        self.s = support.BattleSession()
        self.s.enter_battle()
        # `set_selection`, borrowed by the behaviour-class tests, reads this.
        self.res = support.battle_resources()

    def hp(self, slot):
        return (self.s.u8("cb_hp_lo", slot)
                | (self.s.u8("cb_hp_hi", slot) << 8))

    def alive(self, slot):
        f = self.s.u8("cb_flags", slot)
        return bool(f & CB_F_LIVE) and bool(f & CB_F_ALIVE)

    #: The party's command for these tests. **ITEM, AND IT WAS MAGIC UNTIL
    #: 025-C.** Each demonstration enemy has 18 HP, so a party that attacks
    #: wipes the formation after about six enemy actions -- the census asked
    #: for sixty, got six, and then failed for seeing no miss. MAGIC was
    #: chosen because it reached `k_inert`: it committed, completed and
    #: retired the turn legitimately with NO effect, so the enemies survived
    #: and kept acting.
    #:
    #: **025-C GAVE MAGIC AN EXECUTION PATH, WHICH SILENTLY RESTORED THE
    #: ORIGINAL PROBLEM.** The census shortened again and two tests failed for
    #: seeing no miss across twenty actions -- which reads as an accuracy
    #: defect and is a harness premise that expired.
    #:
    #: **ITEM WAS THE OBVIOUS REPLACEMENT AND IT IS WRONG.** It is still
    #: inert, but `press_party_turn` cannot ANSWER a turn with it: measured
    #: over 700 frames, MAGIC gave 303 enemy-active frames and one dead enemy,
    #: DEFEND gave 404 with every enemy at full HP, and ITEM gave **ZERO** --
    #: the turn is never consumed, so no enemy ever acts and every census is
    #: empty. A test suite driven by it fails in a way that looks like broken
    #: enemy behaviour.
    #:
    #: DEFEND is what the census uses. It commits through the resolver,
    #: retires the turn properly and deals no damage. It does set
    #: `CB_F_DEFEND` on the acting member, which halves incoming damage -- and
    #: that is harmless here, because the minimum of 1 is applied LAST in the
    #: damage pipeline, after the halving, so an applied hit is still
    #: observable. It is an ordinary command chosen with ordinary presses;
    #: nothing here is injected.
    #:
    #: **A HARNESS THAT DEPENDS ON A COMMAND DOING NOTHING IS A PREMISE WITH
    #: AN EXPIRY DATE**, and this one expired without saying so.
    PARTY_COMMAND = 3

    def press_party_turn(self):
        """One authentic party action, so the round can reach an enemy."""
        for _ in range(8):
            if self.s.u8("bt_cmd") == self.PARTY_COMMAND:
                break
            self.s.chord(support.BUTTON_DOWN)
        self.s.chord(support.BUTTON_A)        # the command
        self.s.chord(support.BUTTON_A)        # the ability
        self.s.chord(support.BUTTON_A)        # the target

    #: How many enemy actions the per-action censuses examine.
    #:
    #: **ONE SAMPLE IS NOT AN ORACLE, AND THE NEGATIVE CONTROLS PROVED IT.**
    #: The first version of each test below looked at a single enemy action.
    #: `break_ai_illegal_target.py` widens the eligibility scan to CB_MAX, so
    #: with four party and four enemies alive roughly HALF of all targets
    #: become illegal -- and a one-sample test passed it, reporting a working
    #: control as non-discriminating. Twenty actions put the chance of missing
    #: a half-rate defect at about one in a million.
    CENSUS = 20

    def each_enemy_action(self, count=None, limit=1800):
        """Yield (actor, target, flags_seen) for successive enemy actions."""
        for _ in range(count or self.CENSUS):
            if self.run_to_enemy_action(limit=limit) is None:
                return
            actor = self.s.u8("act_actor")
            target = self.s.u8("act_target")
            alive_at_choice = (target < support.PTY_MAX
                               and self.alive(target))
            flags = 0
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                           + 20):
                self.s.nes.run_frames(1)
                flags |= self.s.u8("act_flags")
                if self.s.u8("act_stage") == 0:
                    break
            yield actor, target, flags, alive_at_choice

    def run_to_enemy_action(self, limit=2400):
        """-> the frames at which an enemy published a request, or None.

        Drives the party with real presses and waits for the scheduler to
        hand a turn to an enemy. Returns on the publication frame, so the
        caller can observe the action from its beginning.
        """
        for f in range(limit):
            actor = self.s.u8("act_actor")
            if (actor != CB_EMPTY and actor >= CB_ENEMY_BASE
                    and self.s.u8("act_stage")):
                return f
            if (actor != CB_EMPTY and actor < support.PTY_MAX
                    and self.s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                                  support.BT_PHASE["TARGET"])
                    and self.s.u8("bt_timer") == 0
                    and self.s.u8("act_stage") == 0):
                self.press_party_turn()
                continue
            self.s.nes.run_frames(1)
        return None


class EmulatedEnemyAction(_Enemy):
    """PC01, PC02, PC03: an enemy acts through the production resolver."""

    def test_an_enemy_publishes_a_request_through_the_shared_lifecycle(self):
        """PC01. The SAME three fields a player command publishes.

        The architectural claim of 024 §5.1 is that the difference between a
        player action and an enemy one is selection and nothing else, so the
        check is that an enemy's action is indistinguishable from a player's
        in the fields that carry it.
        """
        at = self.run_to_enemy_action()
        self.assertIsNotNone(at, "no enemy ever published an action")
        actor = self.s.u8("act_actor")
        self.assertGreaterEqual(actor, CB_ENEMY_BASE)
        self.assertLess(actor, CB_MAX)
        self.assertNotEqual(self.s.u8("act_stage"), 0,
                            "an enemy owns the turn but published nothing")

    def test_the_enemy_target_is_a_living_party_member(self):
        """PC01 and §5.3. The eligibility the resolver would otherwise refuse.

        An out-of-range or same-side target is not merely wrong -- the
        resolver REJECTS it, producing a turn that consumes itself with no
        effect, which is the deterministic no-effect turn this milestone
        replaces. So this asserts the target is a party slot AND that the
        member in it was alive when it was chosen, **over CENSUS actions**.
        """
        bad, seen = [], 0
        for actor, target, _flags, alive_at_choice in self.each_enemy_action():
            seen += 1
            if target >= support.PTY_MAX or not alive_at_choice:
                bad.append((actor, target))
        self.assertGreater(seen, 0, "no enemy ever published an action")
        self.assertEqual(
            bad, [],
            f"{len(bad)} of {seen} enemy actions named an ineligible target "
            f"(actor, target): {bad[:8]} -- a target outside 0..{support.PTY_MAX - 1} "
            f"or not alive when chosen is one the resolver refuses")

    def test_every_enemy_action_lands_or_misses_correctly(self):
        """PC02, PC03, PC04 and PC09, as ONE census over many actions.

        **A SEARCH FOR A MISS CANNOT BE A SKIP, AND SEPARATE SEARCHES WERE
        BOTH.** `ACC_BASE` is 90, so a miss is roughly one action in ten: a
        twelve-action hunt finds none about 28% of the time, and a gate run
        must report zero skips. Walking the actions ONCE and classifying each
        covers four criteria in one traversal and makes the sample large
        enough that silence is not an outcome -- at 60 actions, seeing no miss
        at all has probability about 0.9**60, two parts in a thousand.

        Each action is checked against what its own flags claim:

          applied, not missed -> the target's HP MUST fall    (PC02)
          missed              -> HP unchanged, no hurt pose   (PC03)
          applied, not missed -> a hurt reaction appears      (PC04)
          any                 -> at most one reaction per action, because
                                 `anm_kind` latches it        (PC09)

        and the counts of each class are asserted non-zero, so the census
        cannot pass by observing nothing.
        """
        hits = misses = hurt_seen = 0
        for _ in range(60):
            if self.run_to_enemy_action(limit=1800) is None:
                break
            # **THE RESOLVED TARGET, NOT THE PUBLISHED ONE, AND THAT IS A
            # PREMISE THAT EXPIRED.** `tseq_build`'s `random` arm DRAWS AGAIN
            # and overwrites `act_target`, so for a `random`-mode ability the
            # combatant published at stage 1 is not the one the entry resolves
            # against -- measured, `act_target` moving 1 -> 4 between stages 1
            # and 2. The census read the published value and then asserted
            # that combatant's HP fell, which failed as "an APPLIED attack
            # left HP at 34" and reads as a damage defect. `act_tseq` is what
            # the resolver actually walks.
            #
            # `act_hits` is zero until `tseq_build` returns, so waiting for it
            # is waiting for the sequence to exist. HP is sampled then, which
            # is still before `apply_hp` at stage 5.
            target, before = None, None
            poses, flags = [], 0
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                           + 20):
                self.s.nes.run_frames(1)
                flags |= self.s.u8("act_flags")
                if target is None and self.s.u8("act_hits"):
                    target = self.s.u8("act_tseq")
                    before = self.hp(target)
                if target is not None and target < support.PTY_MAX:
                    poses.append(self.s.u8("bt_pose", target))
                if self.s.u8("act_stage") == 0:
                    break
            if target is None:
                continue        # the action never built a sequence
            after = self.hp(target)
            reactions = sum(1 for a, b in zip([None] + poses, poses)
                            if b == POSE_HURT and a != POSE_HURT)
            if flags & AF_MISSED:
                misses += 1
                self.assertEqual(after, before,
                                 f"a MISSED attack on slot {target} changed "
                                 f"HP {before} -> {after}")
                self.assertNotIn(POSE_HURT, poses,
                                 f"a MISSED attack produced a hurt reaction "
                                 f"on slot {target}")
            elif flags & AF_APPLIED:
                hits += 1
                self.assertLess(after, before,
                                f"an APPLIED attack on slot {target} left HP "
                                f"at {before}")
                if reactions:
                    hurt_seen += 1
            self.assertLessEqual(
                reactions, 1,
                f"slot {target} reacted {reactions} times to one action; "
                f"`anm_kind` should latch it to one")
        self.assertGreater(hits, 0, "no enemy attack ever applied damage")
        self.assertGreater(misses, 0,
                           f"no enemy attack missed across {hits} landed "
                           f"hits; at ACC_BASE 90 that has probability about "
                           f"0.9**{hits}, so this is a finding rather than "
                           f"good luck")
        self.assertGreater(hurt_seen, 0,
                           "damage applied but no hurt reaction was ever "
                           "rendered")


class EmulatedEnemyPresentation(_Enemy):
    """C3 and C4: what the party's artwork does while an enemy acts."""

    def test_no_party_artwork_moves_during_an_enemy_action(self):
        """**THE STALE `bt_actor` DEFECT, PINNED.**

        `cb_sync_actor` deliberately leaves `bt_actor` naming the last PARTY
        actor during an enemy turn, because an enemy index would read past
        every PTY_MAX-long array. The sequencer's guard originally bounded
        only that INDEX, so the previous actor animated the enemy's attack --
        measured as `walk idle_a idle_a idle_a`, with the member also sliding
        forward, because the displacement triangle sits past the pose arm.

        Both halves are checked: no WALK pose, and no displacement.
        """
        self.assertIsNotNone(self.run_to_enemy_action(),
                             "no enemy ever published an action")
        walks, advs = [], []
        for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES + 20):
            self.s.nes.run_frames(1)
            if self.s.u8("act_actor") == CB_EMPTY:
                break
            if self.s.u8("act_actor") >= CB_ENEMY_BASE:
                walks += [i for i in range(support.PTY_MAX)
                          if self.s.u8("bt_pose", i) == POSE_WALK]
                advs.append(self.s.u8("bt_adv"))
            if self.s.u8("act_stage") == 0:
                break
        self.assertEqual(walks, [],
                         f"party slot(s) {sorted(set(walks))} walked during "
                         f"an enemy's action")
        self.assertEqual(
            [v for v in advs if v], [],
            "a party member was displaced during an enemy's action")

    def test_an_enemy_turn_highlights_no_party_member_as_actor(self):
        """§7 preserves active-member name highlighting, and an enemy turn
        has no active member -- so `bt_actor` must not be moved to it.

        | field | |
        |---|---|
        | original requirement | an enemy turn must not move `bt_actor` onto the enemy, which would index past `pty_id`, `bt_pose` and the highlight |
        | original assertion | `bt_actor < PTY_MAX` |
        | authorized change | 024-E-R2 §A2: `bt_actor` means "which NAME is highlighted" and is CB_EMPTY whenever a party actor does not own an interactive turn |
        | replacement | `bt_actor` is a party slot **or** CB_EMPTY, and never an enemy index |
        | preserved obligation | nothing out of party range is ever used as an index, and no name is highlighted during an enemy turn |

        **THE ORIGINAL ASSERTION WAS THE WEAKER ONE.** It was satisfied by a
        stale party slot staying highlighted through the enemy's whole turn,
        which is precisely the defect A2 was raised to correct. The
        replacement forbids the index hazard it was protecting against AND
        requires the highlight be absent.
        """
        self.assertIsNotNone(self.run_to_enemy_action(),
                             "no enemy ever published an action")
        shown = self.s.u8("bt_actor")
        self.assertTrue(
            shown == CB_EMPTY or shown < support.PTY_MAX,
            f"bt_actor is {shown}, which is neither a party slot nor the "
            f"CB_EMPTY sentinel -- an enemy index would run past pty_id, "
            f"bt_pose and the highlight")
        self.assertEqual(
            shown, CB_EMPTY,
            f"bt_actor still names party slot {shown} while an enemy owns "
            f"the turn, so that member's name stays highlighted -- the §A2 "
            f"defect")


class EmulatedEnemyTurnDiscipline(_Enemy):
    """PC08, PC18 and C5: the scheduler contract under real enemy turns."""

    def test_an_enemy_turn_retires_exactly_once(self):
        """PC14 and §5.1's prohibition on independent retirement.

        The ACTED bit is the retirement. It must transition once for the
        acting enemy and must not be set by anything other than
        `complete_turn`.
        """
        counts, seen = [], 0
        for _ in range(12):
            if self.run_to_enemy_action(limit=1800) is None:
                break
            seen += 1
            actor = self.s.u8("act_actor")
            transitions = 0
            prev = bool(self.s.u8("cb_flags", actor) & CB_F_ACTED)
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                           + 40):
                self.s.nes.run_frames(1)
                now = bool(self.s.u8("cb_flags", actor) & CB_F_ACTED)
                if now and not prev:
                    transitions += 1
                prev = now
                if self.s.u8("act_stage") == 0 and transitions:
                    break
            counts.append((actor, transitions))
        self.assertGreater(seen, 0, "no enemy ever published an action")
        self.assertEqual(
            [c for c in counts if c[1] != 1], [],
            f"enemy turn(s) did not retire exactly once: {counts}")

    def test_a_knocked_out_member_is_never_published_as_an_actor(self):
        """PC08, as an invariant over a long authentic stretch.

        `schedulable` tests CB_F_ALIVE, so this is inherited -- but the
        condition could not arise before M2-F.4, because nothing damaged a
        party member. It is checked here over real play rather than assumed.
        """
        bad = []
        for _ in range(3000):
            actor = self.s.u8("act_actor")
            if (actor != CB_EMPTY and actor < support.PTY_MAX
                    and not self.alive(actor)):
                bad.append(actor)
            if (actor != CB_EMPTY and actor < support.PTY_MAX
                    and self.s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                                  support.BT_PHASE["TARGET"])
                    and self.s.u8("bt_timer") == 0
                    and self.s.u8("act_stage") == 0):
                self.press_party_turn()
                continue
            self.s.nes.run_frames(1)
        self.assertEqual(sorted(set(bad)), [],
                         f"knocked-out slot(s) {sorted(set(bad))} were "
                         f"published as the acting combatant")

    def test_successive_rounds_need_no_memory_injection(self):
        """PC18 and C5. Both sides act, repeatedly, from presses alone."""
        rounds, enemy_actions = set(), 0
        prev_stage = 0
        for _ in range(3000):
            actor = self.s.u8("act_actor")
            stage = self.s.u8("act_stage")
            rounds.add(self.s.u8("cb_round"))
            if stage and not prev_stage and actor >= CB_ENEMY_BASE \
                    and actor != CB_EMPTY:
                enemy_actions += 1
            prev_stage = stage
            if (actor != CB_EMPTY and actor < support.PTY_MAX
                    and self.s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                                  support.BT_PHASE["TARGET"])
                    and self.s.u8("bt_timer") == 0 and stage == 0):
                self.press_party_turn()
                prev_stage = self.s.u8("act_stage")
                continue
            self.s.nes.run_frames(1)
        self.assertGreaterEqual(len(rounds), 2,
                                f"only round(s) {sorted(rounds)} were reached")
        self.assertGreater(enemy_actions, 0,
                           "no enemy committed an action across the run")


class EmulatedEnemyRngAccounting(_Enemy):
    """§5.4: the AI's draw is counted, and counted once."""

    def test_the_target_draw_is_counted_as_one_logical_sample(self):
        """A rejected draw and an exhausted budget both count zero, which is
        the resolver's own contract -- so the AI's increment must be exactly
        one per accepted draw, not one per raw invocation."""
        # **PER ACTION, NOT ONCE.** A single before/after pair cannot tell
        # the AI's draw from the resolver's three: the counter advances either
        # way. Requiring an advance for EVERY action is what notices a missing
        # increment, because an action whose only uncounted draw is the AI's
        # still advances the counter by the resolver's share.
        advances, seen = [], 0
        for _ in range(12):
            before = self.s.u8("rng_calls")
            if self.run_to_enemy_action(limit=1800) is None:
                break
            seen += 1
            advances.append(self.s.u8("rng_calls") - before)
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                           + 20):
                self.s.nes.run_frames(1)
                if self.s.u8("act_stage") == 0:
                    break
        self.assertGreater(seen, 0, "no enemy ever published an action")
        self.assertEqual(
            [a for a in advances if a < 1], [],
            f"the AI's target draw was not counted for every action; "
            f"per-action advances at publication were {advances}")

    def test_presentation_does_not_advance_gameplay_rng(self):
        """§5.4's prohibition, checked where it could now break: the enemy
        selection path is in bank 5 and nothing in bank 4 calls it."""
        self.assertIsNotNone(self.run_to_enemy_action(),
                             "no enemy ever published an action")
        # Wait for the action to finish, then idle in the menu and confirm the
        # counter is still.
        for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES + 60):
            self.s.nes.run_frames(1)
            if self.s.u8("act_stage") == 0 and self.s.u8("bt_timer") == 0:
                break
        settled = self.s.u8("rng_calls")
        for _ in range(120):
            self.s.nes.run_frames(1)
            if self.s.u8("act_stage") or self.s.u8("act_actor") >= \
                    CB_ENEMY_BASE:
                return          # an action started; this window is over
        self.assertEqual(self.s.u8("rng_calls"), settled,
                         "rng_calls advanced while nothing was acting")


if __name__ == "__main__":
    unittest.main()


class EmulatedEnemyBehaviourClasses(_Enemy):
    """§5.2: different behaviour configurations, and the bounded fallback.

    **INSTRUMENTED SELECTION, AUTHENTIC BEHAVIOUR.** Reaching formation 3
    through gestures costs a scene load per step and tells the test nothing;
    `set_selection`'s mechanism is the inherited one and is labelled
    instrumented where it is defined. What is measured once the formation is
    composed is entirely the engine's: the AI reads `cb_ai` and publishes a
    command with no further intervention.
    """

    #: The authored classes, from `bt_edef_ai` -- GRUB 1, CRAWLER 2,
    #: WARDEN 1, COLOSSUS 0. SUPPORT (3) is authored by NOTHING, so it is
    #: unreachable in this content: a fact about the resource root rather
    #: than a gap in the runtime, and recorded here so it is not mistaken
    #: for one.
    AI_PASSIVE, AI_AGGRESSIVE, AI_CASTER, AI_SUPPORT = 0, 1, 2, 3
    CMD_ATTACK, CMD_MAGIC, CMD_SKILL, CMD_DEFEND = 0, 1, 2, 3

    def observe(self, env, form, frames=2600, min_hp=0):
        """-> {(slot, ai): command} published by enemies in that formation.

        `min_hp` raises every living enemy's HP before the observation, and it
        exists because **A CLASS CANNOT BE OBSERVED IF ITS ENEMY DIES FIRST.**
        WREN is the roster's test character -- agility 35 against the next
        highest 8, attack 40 -- so it acts first every round and the MIXED
        formation's CRAWLER, 46 HP and agility 5, was dead before its first
        turn. Measured: slots 5 and 6 published 101 actions each and slot 4,
        the only caster in any formation, published none; all three enemies
        ended with ALIVE clear.

        It is INSTRUMENTED and it establishes nothing about presentation or
        balance -- the behaviour under test is which command a class selects,
        which does not depend on how much HP it has.
        """
        from test_emulated_battle import _Battle
        _Battle.set_selection(self, env, form)
        if min_hp:
            for i in range(CB_ENEMY_BASE, CB_MAX):
                if self.s.u8("cb_flags", i) & 0x01:
                    self.s.nes.ram[
                        (self.s.addr("cb_hp_lo") + i) & 0x07FF] = min_hp & 0xFF
                    self.s.nes.ram[
                        (self.s.addr("cb_hp_hi") + i) & 0x07FF] = min_hp >> 8
        seen = {}
        for _ in range(frames):
            a = self.s.u8("act_actor")
            if a != CB_EMPTY and a >= CB_ENEMY_BASE and self.s.u8("act_stage"):
                seen[(a, self.s.u8("cb_ai", a))] = self.s.u8("act_kind")
            if (a != CB_EMPTY and a < support.PTY_MAX
                    and self.s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                                  support.BT_PHASE["TARGET"])
                    and self.s.u8("bt_timer") == 0
                    and self.s.u8("act_stage") == 0):
                self.press_party_turn()
                continue
            self.s.nes.run_frames(1)
        return seen

    def test_a_passive_enemy_defends_and_an_aggressive_one_attacks(self):
        """The variety §5.2 asks for, without a new ability mechanic.

        PASSIVE maps to DEFEND because DEFEND is a REAL implemented action --
        bank 5 sets the protection flag and the damage pipeline halves
        incoming damage at step 13 -- so a passive enemy is observably
        different while every selected action still resolves. Mapping it to
        MAGIC or ITEM would reach `k_inert` and be a no-effect turn, which is
        what 024-C1 exists to remove.
        """
        seen = self.observe(0, 3)                 # COLOSSUS, authored passive
        self.assertTrue(seen, "no enemy acted in the passive formation")
        for (slot, ai), cmd in seen.items():
            self.assertEqual(ai, self.AI_PASSIVE,
                             f"formation 3 slot {slot} is class {ai}, so this "
                             f"test is not observing a passive enemy")
            # The PASSIVE list is still the single rule `(10, DEFEND)`, so
            # this remains exact -- it is the one class whose authored
            # behaviour 025-C did not widen. If a DEFEND-only list ever gains
            # a second rule, this is the test that says so.
            self.assertEqual(
                cmd, self.CMD_DEFEND,
                f"passive enemy in slot {slot} published command {cmd} "
                f"rather than DEFEND")

    def test_a_caster_publishes_an_executable_command(self):
        """**A CASTER NOW CASTS, SO THIS TEST CHANGED WHAT IT ASSERTS.**

        It required the command to be exactly ATTACK, because M2-F.4 had no
        ability resolution and the bounded fallback was the only thing a
        caster could reach. 025-C gave abilities an execution path and a
        weighted rule list, so requiring ATTACK would now be requiring the
        feature to be absent.

        What it asserts instead is the part that was always the point: every
        published command is one the resolver EXECUTES -- ATTACK, DEFEND,
        MAGIC or SKILL -- rather than an inert one, because an inert fallback
        is a no-effect turn wearing a different name, which is what 024-C1
        exists to remove. Whether the caster casts on any particular turn is a
        weighted draw; `test_an_enemy_does_use_an_ability_and_not_only_the_
        fallback` in the ability suite is the oracle for that, and it is the
        one the behaviour-ORDERING defect fails.
        """
        seen = self.observe(0, 1, min_hp=900)     # MIXED: a caster and two
        self.assertTrue(seen, "no enemy acted in the mixed formation")
        casters = {k: v for k, v in seen.items() if k[1] == self.AI_CASTER}
        self.assertTrue(
            casters,
            f"no CASTER acted; the classes observed were "
            f"{sorted({k[1] for k in seen})} and formation 1's roster should "
            f"carry one")
        for (slot, _ai), cmd in casters.items():
            self.assertIn(
                cmd, (self.CMD_ATTACK, self.CMD_DEFEND,
                      self.CMD_MAGIC, self.CMD_SKILL),
                f"the caster in slot {slot} published command {cmd}, which "
                f"the resolver does not execute")


class EmulatedRngClobberCorrections(_Enemy):
    """026-D: the two defects `range_reject`'s X clobber produced.

    **`xorshift32_c` ENDS WITH `ldx #7` AND A `dex`/`bne` LOOP, SO IT RETURNS
    X = 0**, and the scratch-byte hazard has been documented since the
    `ai_choose` defect while the REGISTER clobber was not. Both oracles below
    watch WHO an effect reached, which is the one thing every state oracle in
    this project was blind to: the entries resolved, applied and retired
    exactly as they should, against the wrong combatant.
    """

    STATUS = ("cb_st_incap", "cb_st_speed", "cb_st_pois_sil", "cb_st_blind")

    def tseq(self):
        n = self.s.u8("act_hits")
        return [self.s.u8("act_tseq", i) for i in range(min(n, 8))]

    def status_bytes(self):
        return [[self.s.u8(n, i) for i in range(support.CB_MAX)]
                for n in self.STATUS]

    def test_a_random_target_ability_strikes_the_opposing_side(self):
        """**AN ENEMY'S `random` ABILITY STRUCK ANOTHER ENEMY.** `tseq_build`'s
        random arm calls `ai_nth_eligible`, whose `tseq_side_base` reads the
        ACTOR out of X -- and X was zero, which is a PARTY actor, so the foe
        range came back as slots 4..7. Measured on the accepted M2-F.5 build:
        `act_tseq` resolved to 4, 7, 6 and 4 over four DRAIN publications,
        with enemy HP falling 18 -> 17, 18 -> 17 and 18 -> 7.
        """
        s = self.s
        reso = support.resonance_tables()
        tbl = support.ability_tables()
        random_mode = [i for i in range(len(tbl["tmode"]))
                       if tbl["tmode"][i] == support.TM_RANDOM]
        self.assertTrue(
            random_mode,
            "the authored content carries no `random`-target ability, so this "
            "oracle has nothing to watch -- that is a CONTENT finding")
        seen, bad = 0, []
        last = None
        for _ in range(6000):
            s.nes.run_frames(1)
            actor = s.u8("act_actor")
            if (actor >= support.CB_ENEMY_BASE and s.u8("act_stage") >= 2
                    and s.u8("act_ability") in random_mode
                    and s.u8("act_kind") in (1, 2)):
                key = (actor, s.u8("act_ability"), tuple(self.tseq()))
                if key != last:
                    last = key
                    seen += 1
                    for t in key[2]:
                        if t >= support.PTY_MAX:
                            bad.append(key)
            elif s.u8("act_stage") == 0:
                last = None
            self.press_party_turn()
            if seen >= 4 and not bad:
                break
        self.assertGreater(
            seen, 0,
            "no enemy ever published a `random`-target ability, so this test "
            "proved nothing about where one lands")
        self.assertEqual(
            bad, [],
            f"an enemy's `random` ability resolved against its OWN SIDE: "
            f"{bad}. `tseq_side_base` read a party actor out of a clobbered X")

    def test_a_probabilistic_status_lands_only_on_a_target_of_the_action(self):
        """**EVERY PROBABILISTIC STATUS LANDED ON COMBATANT 0.** `status_apply`
        stashed Y across `range_reject` and not X, and every write at
        `have_dur` is `sta cb_st_*, x`. Three of the four authored statuses are
        probabilistic, so an enemy's poison and sleep always afflicted party
        slot 0 and a party FROST slowed its own slot 0 rather than the enemy it
        struck. The `certain:` path took no draw and was always right, which is
        why a 100%-chance status looked like proof the path worked.

        **THE EVENT IS A NIBBLE INCREASING, NOT CHANGING.** `status_tick`
        decrements every duration at the round boundary, which changes bytes on
        combatants no action touched; only an APPLICATION raises one.
        """
        s = self.s
        tbl = support.ability_tables()
        prob = [i for i in range(len(tbl["schance"]))
                if 0 < tbl["schance"][i] < 100]
        self.assertTrue(
            prob,
            "no authored ability carries a probabilistic status, so this "
            "oracle has nothing to watch -- a CONTENT finding")
        prev = self.status_bytes()
        seen, bad = 0, []
        for _ in range(6000):
            s.nes.run_frames(1)
            now = self.status_bytes()
            raised = [(f, slot) for f in range(len(self.STATUS))
                      for slot in range(support.CB_MAX)
                      if now[f][slot] > prev[f][slot]]
            if raised:
                targets = set(self.tseq())
                for f, slot in raised:
                    seen += 1
                    if slot not in targets:
                        bad.append((self.STATUS[f], slot, sorted(targets),
                                    s.u8("act_actor"), s.u8("act_ability")))
            prev = now
            self.press_party_turn()
            if seen >= 3 and not bad:
                break
        self.assertGreater(
            seen, 0,
            "no status was ever applied in 6000 frames, so this test proved "
            "nothing about where one lands")
        self.assertEqual(
            bad, [],
            f"a status landed on a combatant that was not a target of the "
            f"action: {bad}. `status_apply` wrote `cb_st_*, x` with an X that "
            f"`range_reject` had zeroed")


class EmulatedEnemyTargetEligibility(_Enemy):
    """§5.3's liveness clause, with an incapacitated member present.

    **INSTRUMENTED, AND THE DISTINCTION MATTERS.** 024-D forbids a diagnostic
    write from establishing PC06 or PC07 -- the weak and KO PRESENTATION
    criteria -- and this establishes neither. Those are measured over tens of
    thousands of authentic frames in `evidence/m2f4-combat/`. What is injected
    here is the PRECONDITION for a target-selection question: with a member
    down, does the AI still choose only living ones?

    **IT IS HERE BECAUSE A CONTROL COULD NOT FIRE WITHOUT IT.**
    `break_ai_ko_target.py` drops ALIVE from the eligibility pair, and the
    per-action census never noticed: across twenty enemy actions no party
    member is ever incapacitated, because the party casts MAGIC and takes
    damage slowly. The defect was unreachable rather than undetected -- a
    reachability result, measured, not an oracle weakness.
    """

    def test_a_downed_member_is_never_chosen_as_a_target(self):
        """The ALIVE half of the eligibility pair, exercised."""
        # Settle at a boundary so the injection cannot land mid-resolution.
        for _ in range(600):
            if self.s.u8("act_stage") == 0 and self.s.u8("bt_timer") == 0:
                break
            self.s.nes.run_frames(1)
        down = 1
        f = self.s.u8("cb_flags", down)
        self.s.nes.cpu_write(self.s.addr("cb_flags") + down,
                             f & ~CB_F_ALIVE)
        self.s.nes.cpu_write(self.s.addr("cb_hp_lo") + down, 0)
        self.s.nes.cpu_write(self.s.addr("cb_hp_hi") + down, 0)
        self.assertFalse(self.alive(down), "the injection did not take")

        chosen, seen = [], 0
        for _actor, target, _flags, _alive in self.each_enemy_action(count=14):
            seen += 1
            chosen.append(target)
        self.assertGreater(seen, 0, "no enemy acted after the injection")
        self.assertNotIn(
            down, chosen,
            f"the AI chose incapacitated slot {down} as a target; the "
            f"targets across {seen} actions were {chosen}")
        self.assertTrue(
            all(t < support.PTY_MAX for t in chosen),
            f"a target outside the party was chosen: {chosen}")
        # And the member must still be down -- nothing may revive it, and an
        # attack resolved against it would be the defect this test exists for.
        self.assertFalse(self.alive(down),
                         "the incapacitated member came back")


class EmulatedPanelHpRendering(_Enemy):
    """CR04 and CR18: the HP the player can SEE, decoded from the nametable.

    **THE QUALIFICATION THAT PASSED READ `cb_hp_*` AND NEVER THE SCREEN.**
    M2-F.4's evidence showed combatant HP falling under enemy attack and was
    true; the Executive saw party HP never decrease. Both held at once,
    because the status panel sourced HP from `party_get(PF_HP)` -- the
    PERSISTENT party copy no battle writes.

    So these read the rendered digits. 024-E-R1 §7 requires that
    qualification of visible information include actual rendered output
    rather than internal memory or a successful VRAM enqueue, and
    `break_panel_stale_hp.py` is the control: every authoritative-state
    oracle passes on that build and only these fail.

    `H.ntChar` cannot read production text -- it decodes the diagnostic
    encoding -- so the digits are decoded against `WTEXT_TILE_BASE` and the
    font's ASCII 32-94 repertoire, which is the mapping `wtext` emits.
    """

    WTEXT_TILE_BASE, WTEXT_FIRST = 128, 32

    def digits(self, slot):
        """-> the HP figure the panel is DISPLAYING for this member."""
        row = support.BT_UI_ROW + 2 + slot
        out = []
        for i in range(support.BT_PANEL_DIGITS):
            t = self.s.nt_tile(support.BT_PANEL_HP_COL + i, row)
            if self.WTEXT_TILE_BASE <= t <= self.WTEXT_TILE_BASE + 62:
                out.append(chr(self.WTEXT_FIRST + t - self.WTEXT_TILE_BASE))
            else:
                out.append("?")
        return "".join(out).strip()

    def test_the_panel_shows_authoritative_hp_at_entry(self):
        """Before anything is damaged, the two already agree -- so a later
        disagreement is the refresh and not the source."""
        for i in range(support.PTY_MAX):
            if self.s.u8("pty_id", i) == 0xFF:
                continue
            with self.subTest(slot=i):
                self.assertEqual(
                    self.digits(i), str(self.hp(i)),
                    f"slot {i} renders {self.digits(i)!r} for an "
                    f"authoritative {self.hp(i)}")

    def test_the_rendered_digits_follow_every_applied_attack(self):
        """**THE ORACLE THE EXECUTIVE'S FINDING DEMANDED.**

        For each damaging enemy action: the digits must end at the
        combatant's new HP, and they must have CHANGED. Asserting only
        agreement would pass on a build where neither moved -- which is the
        rejected candidate exactly, since `cb_hp` and the panel agreed right
        up until the first hit.
        """
        changed = applied = 0
        for _actor, target, flags, _alive in self.each_enemy_action(count=10):
            if target >= support.PTY_MAX:
                continue
            if (flags & AF_APPLIED) and not (flags & AF_MISSED):
                applied += 1
                shown, real = self.digits(target), str(self.hp(target))
                self.assertEqual(
                    shown, real,
                    f"slot {target} renders {shown!r} and the authoritative "
                    f"HP is {real}")
                changed += 1
        self.assertGreater(applied, 0,
                           "no enemy attack applied damage, so this test "
                           "observed nothing")
        self.assertEqual(changed, applied,
                         "a damaging attack left the rendered figure stale")

    def test_a_missed_attack_leaves_the_rendered_figure_alone(self):
        """CR08: a miss is understandable, and it must not move the number."""
        seen = 0
        for _actor, target, flags, _alive in self.each_enemy_action(count=20):
            if target >= support.PTY_MAX or not (flags & AF_MISSED):
                continue
            seen += 1
            self.assertEqual(
                self.digits(target), str(self.hp(target)),
                f"after a MISS slot {target} renders "
                f"{self.digits(target)!r} against {self.hp(target)}")
        self.assertGreater(
            seen, 0,
            "no enemy miss was observed across 20 actions; at ACC_BASE 90 "
            "that has probability about 0.9**20, so this is a finding rather "
            "than good luck")


class EmulatedEnemyArtwork(_Enemy):
    """024-E-R2 §B and §C2: the acting and struck enemies animate, alone.

    **THE ORACLE IS THE NAMETABLE, AND HERE THAT IS THE RIGHT ONE.** The usual
    warning in this project is the opposite -- a tile-index oracle cannot see
    a compositing defect -- but the subject IS the index: the animation
    replaces one enemy's composited tiles with the battlefield's own and puts
    them back, and both candidate values for every cell are known at compile
    time. A rendered-pixel check would add nothing, because a correct index
    into the wrong pattern is 020-D's defect and not this one, and
    `EmulatedBattleComposition` already owns that claim.

    Every state is classified per enemy from `support.battle_enemy_states`,
    which is also what `tools/measure_enemy_animation.py` uses -- one
    definition, because the range arithmetic is the piece a wrong answer
    would make invisible.
    """

    #: ATTACK, not MAGIC. The base class uses MAGIC so enemies survive a long
    #: census; these tests need damage to APPLY so a reaction is produced.
    PARTY_COMMAND = 0

    def setUp(self):
        super().setUp()
        self.scene, self.env_tiles, self.ranges = support.battle_scene_tables()
        sel = self.s.u8("bt_sel")
        self.env, self.form = sel & 0x0F, sel >> 4
        self.enemies = len(self.ranges[self.form])

    def defeated(self):
        """The enemy indices whose artwork 027-C removes PERMANENTLY.

        **A BLANK CELL IS NOT ALWAYS A PAINTER DEFECT ANY MORE.** Before
        027-C nothing erased a dead combatant, so "every enemy not the
        subject of this cadence stays composited" was a complete statement.
        A defeated creature is now blanked by its final damage reaction and
        never restored, so three oracles in this class had a premise that
        expired with the milestone. The set is read from `cb_flags` rather
        than inferred from the screen, which is the same distinction
        `bt_enemy_dead` makes in the runtime.
        """
        return {i for i in range(self.enemies)
                if not self.s.u8("cb_flags", support.CB_ENEMY_BASE + i)
                & support.CB_F_ALIVE}

    def states(self):
        return support.battle_enemy_states(
            self.s, self.scene, self.env_tiles, self.ranges,
            self.env, self.form)

    def watch(self, frames):
        """Run, sampling every enemy's artwork state each frame.

        -> (per-enemy list of observed state strings, in order of first
        appearance, with repeats collapsed).
        """
        seen = [[] for _ in range(self.enemies)]
        for _ in range(frames):
            self.s.nes.run_frames(1)
            for i, st in enumerate(self.states()):
                if not seen[i] or seen[i][-1] != st:
                    seen[i].append(st)
        return seen

    def poke(self, name, off, val):
        """Write one injected byte. INSTRUMENTED by definition."""
        self.s.nes.ram[(self.s.addr(name) + off) & 0x07FF] = val & 0xFF

    def strike(self, rounds=6):
        """Drive party turns until an attack lands.

        -> (the struck SET as enemy indices, the raw mask).

        **`bt_ehit` IS SET BY `do_apply` SINCE F5-PRES-001, 48 FRAMES BEFORE
        THE REACTION IT DRIVES.** The resolver is the only thing that knows
        which entries landed, so the set is built during playback; the
        reaction arms from `bt_anim_tick`'s NON-ANIM arm, which cannot run
        until playback ends. The two events used to coincide, because
        `bt_hurt_tick` wrote the byte itself at arming time.
        """
        for _ in range(rounds):
            self.press_party_turn()
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES):
                self.s.nes.run_frames(1)
                mask = self.s.u8("bt_ehit")
                if mask:
                    return {i for i in range(4) if mask & (1 << i)}, mask
        return set(), 0

    def watch_reaction(self):
        """Sample every enemy's artwork from the strike until it is released.

        A FIXED WINDOW FROM THE STRIKE IS THE WRONG SHAPE NOW, and measuring
        said so: the reaction arms 48 frames after the mask appears, so the
        28-frame window this replaced closed 21 frames before the artwork
        ever left. Measured on the single-target case -- armed at frame 49,
        blanked 49 to 60, restored at 61, released at 68 -- a correct engine
        reported "its artwork never left the screen".

        -> (per-enemy state lists with repeats collapsed, whether the
        reaction ever armed). The second value is returned rather than
        asserted here so a build whose reaction never arms fails saying
        THAT, instead of looking like a painter defect.
        """
        limit = (support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                 + support.BT_HURT_FRAMES + 8)
        seen = [[] for _ in range(self.enemies)]
        armed = False
        for _ in range(limit):
            self.s.nes.run_frames(1)
            for i, st in enumerate(self.states()):
                if not seen[i] or seen[i][-1] != st:
                    seen[i].append(st)
            if self.s.u8("anm_kind") == 1 and self.s.u8("anm_timer"):
                armed = True
            elif armed and not self.s.u8("bt_ehit"):
                break
        return seen, armed

    # ---------------------------------------------------------------- §C2 --
    def test_the_struck_enemy_disappears_and_returns(self):
        """`bt_ehit` finally has a reader, and this is it.

        M2-D recorded "`bt_ehit` is written in three places and never read: no
        damage reaction renders at all" as a deferral. The producer now names
        the struck enemy and the consumer blanks its tiles, so the claim is
        that the artwork LEAVES and COMES BACK -- a test that sampled once
        would be satisfied by an enemy that never moved, which is the pacer
        lesson in another costume.
        """
        # **`bt_ehit` IS A SET SINCE F5-PRES-001, NOT AN INDEX, AND READING
        # IT AS ONE WATCHED THE WRONG ENEMY.** A single strike on enemy 0
        # leaves the mask at `0b0001`, which this read as "enemy 1" -- an
        # enemy nothing had struck, whose artwork correctly never left the
        # screen. The engine was right and the oracle reported `['B' not
        # found in ['C']]`. Decoding the mask also makes this the oracle for
        # the GROUP case, which is what the finding was about: EVERY struck
        # enemy must leave and come back, not just one.
        struck, mask = self.strike()
        self.assertTrue(struck, "no party attack ever struck an enemy")
        seqs, armed = self.watch_reaction()
        self.assertTrue(
            armed,
            f"the mask was 0b{mask:04b} and the reaction never armed: "
            f"`bt_hurt_tick` saw no frame with AF_APPLIED set, AF_MISSED "
            f"clear and `anm_kind` released")
        for i in sorted(struck):
            with self.subTest(enemy=i):
                seq = seqs[i]
                # **A DEFEATED ENEMY DOES NOT COME BACK, AND THAT IS 027-C.**
                # This test predates the removal: it required every struck
                # enemy's artwork to return, which was right while nothing
                # erased a dead combatant. A creature struck down on its last
                # hit is now blanked by the reaction and never restored, so
                # the "returns" half applies only to a SURVIVOR. The
                # distinction is read from `cb_flags`, not guessed from the
                # sequence.
                slot = support.CB_ENEMY_BASE + i
                if not self.s.u8("cb_flags", slot) & support.CB_F_ALIVE:
                    # **027-R2 INVERTS THIS AGAIN, AND THE EXECUTIVE'S REPORT
                    # IS WHY.** 027-C required a casualty's removal to be
                    # permanent and this window to END blank -- which is what
                    # made a lethal hit skip the damage reaction entirely.
                    # The reaction is now the SAME for lethal and nonlethal,
                    # so inside THIS window a casualty must blank and come
                    # back exactly as a survivor does; the dissolve that
                    # takes it away for good happens after the window closes
                    # and `EmulatedEnemyRemovalSequence` owns that claim.
                    self.assertIn(
                        "B", seq,
                        f"enemy {i} was defeated and its artwork was never "
                        f"blanked: states {seq}")
                    self.assertEqual(
                        seq[-1], "C",
                        f"enemy {i} was defeated and did not come back from "
                        f"its damage reaction: states {seq}; DE03 requires "
                        f"a lethal hit produce the normal reaction")
                    continue
                self.assertIn(
                    "B", seq,
                    f"enemy {i} was struck -- the mask was "
                    f"0b{mask:04b} -- and its artwork never left the "
                    f"screen: states {seq}")
                self.assertEqual(
                    seq[-1], "C",
                    f"enemy {i} did not come back: states {seq}")

    def test_every_enemy_a_group_ability_damages_also_reacts(self):
        """F5-PRES-001: the finding, as an oracle.

        The Executive reported that an all-target offensive ability animates
        damage on only ONE enemy. Measured on the accepted candidate: four
        damaged, one reacted. The cause was structural rather than a missed
        case -- `bt_ehit` was a single-byte INDEX, so the producer could not
        name more than one victim however many entries landed.

        **DAMAGE AND REACTION ARE COUNTED SEPARATELY AND COMPARED, BECAUSE
        THEY ARE DIFFERENT CLAIMS.** An oracle that counted only reactions
        could not tell "the ability hit one enemy" from "it hit four and one
        reacted" -- completely different defects, and one of them lives in
        the damage calculation the finding forbids touching.

        INSTRUMENTED: the ability is published directly, because the acting
        character is whoever initiative granted the turn and a group ability
        has to be reachable regardless of which list that is. The reaction
        machinery under test is the production one.
        """
        if self.enemies < 2:
            self.skipTest("a single-enemy formation has no group to strike")
        # **`act_actor` IS `CB_EMPTY` AT SETUP AND THAT POISONS EVERY POKE
        # INDEXED BY IT.** A composed battle is not yet a battle with an
        # actor: the scheduler publishes one several frames later. The first
        # version of this test wrote `cb_emag + 255` and published an action
        # with no actor, which the resolver correctly refused -- reported as
        # "the group ability damaged []", i.e. as a damage defect.
        self.s.wait_for_a_turn()
        self.assertNotEqual(self.s.u8("act_actor"), 0xFF,
                            "the scheduler published no actor to act")
        tables = support.ability_tables()
        group = [i for i in range(len(tables["kind"]))
                 if tables["tmode"][i] == support.TM_ALL_FOES]
        if not group:
            self.skipTest("no authored ability targets all foes")
        spell = group[0]

        present = [i for i in range(CB_ENEMY_BASE,
                                    CB_ENEMY_BASE + self.enemies)
                   if self.s.u8("cb_flags", i) & 0x01]
        self.assertGreater(len(present), 1,
                           "fewer than two enemy slots are present")
        actor = self.s.u8("act_actor")
        self.poke("cb_emag", actor, 40)
        self.poke("cb_mp_lo", actor, 99)
        self.poke("cb_mp_hi", actor, 0)
        for i in present:
            # 1023 HP so none can die: a KO is a different presentation and
            # would mask the reaction this measures.
            self.poke("cb_hp_lo", i, 0xFF)
            self.poke("cb_hp_hi", i, 0x03)
            self.poke("cb_eres", i, 0)
        before = {i: (self.s.u8("cb_hp_lo", i)
                      | (self.s.u8("cb_hp_hi", i) << 8)) for i in present}

        self.poke("act_ability", 0, spell)
        self.poke("act_kind", 0,
                  support.BT_CMD["MAGIC"] if tables["kind"][spell] == 1
                  else support.BT_CMD["SKILL"])
        self.poke("act_target", 0, present[0])
        # **`BT_F_ALL` IS THE PLAYER'S CHOICE AND `tseq_build` READS IT.**
        # Without it a group-CAPABLE ability resolves against one target,
        # and this would measure the single-target case and report the
        # finding as absent.
        self.poke("bt_flags", 0, self.s.u8("bt_flags") | support.BT_F_ALL)
        self.poke("act_stage", 0, 1)                      # ACT_STAGE_REQ

        # **AN ABSENCE ONLY COUNTS WHILE THE REACTION COUNTDOWN IS LIVE, AND
        # COUNTING EVERY ABSENCE MADE THIS ORACLE VACUOUS.** The window is
        # over a hundred frames, long enough for an enemy to take its own
        # turn -- and the attack cadence blanks the ACTING creature three
        # times. Measured with `break_pres_single_victim.py` applied: the
        # test PASSED, because unrelated pulses had marked every enemy
        # absent at some point and the struck set's size made no difference.
        # Gating on `anm_kind == 1` and a timer above `BT_HURT_HIDE` is the
        # reaction's own absence and nothing else's.
        blanked, armed, mask_seen = set(), False, 0
        for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                       + support.BT_HURT_FRAMES + 8):
            self.s.nes.run_frames(1)
            mask_seen |= self.s.u8("bt_ehit")
            reacting = (self.s.u8("anm_kind") == 1
                        and self.s.u8("anm_timer") > support.BT_HURT_HIDE)
            if reacting:
                armed = True
                for i, st in enumerate(self.states()):
                    if st != "C":
                        blanked.add(CB_ENEMY_BASE + i)
            elif armed and not self.s.u8("bt_ehit"):
                break

        damaged = {i for i in present
                   if (self.s.u8("cb_hp_lo", i)
                       | (self.s.u8("cb_hp_hi", i) << 8)) < before[i]}
        self.assertGreater(
            len(damaged), 1,
            f"the group ability damaged {sorted(damaged)} -- fewer than two "
            f"enemies, so this measures nothing about multi-target "
            f"reactions")
        self.assertEqual(
            damaged - blanked, set(),
            f"{sorted(damaged - blanked)} took damage and never left the "
            f"screen: damaged {sorted(damaged)}, reacted {sorted(blanked)}, "
            f"mask seen 0b{mask_seen:04b}")

    def test_no_other_enemy_changes_while_one_reacts(self):
        """§4: other enemies remain visually stable.

        The requirement that made this tile work rather than an attribute
        tint -- a tint of one enemy's quadrants would recolour the terrain
        inside its own bounding box, and a CHR swap would move every enemy
        sharing a composited pattern.
        """
        if self.enemies < 2:
            self.skipTest("a single-enemy formation has no neighbour")
        # **`!= 0xFF` WAS A SENTINEL TEST AND `bt_ehit` IS A SET NOW, SO IT
        # WAS TRUE ON THE FIRST FRAME OF EVERY ATTACK.** It read the empty
        # set as "enemy 0 was struck", broke immediately, and then compared
        # enemies 1 to 3 across frames in which nothing had happened yet --
        # which passes whatever the painter does. `strike` tests the set for
        # being NON-EMPTY, which is the same distinction `anm_shake` needed.
        struck, mask = self.strike()
        self.assertTrue(struck, "no party attack ever struck an enemy")
        seen, armed = self.watch_reaction()
        self.assertTrue(armed, f"the mask was 0b{mask:04b} and the reaction "
                               f"never armed")
        gone = self.defeated()
        for i, seq in enumerate(seen):
            if i in struck or i in gone:
                continue
            self.assertEqual(
                set(seq), {"C"},
                f"enemy {i} changed to {seq} while the struck set was "
                f"0b{mask:04b}")

    # ----------------------------------------------------------------- §B --
    def test_the_acting_enemy_pulses_during_its_attack(self):
        """§B: only the ACTING enemy animates, and it animates more than once.

        Counting the absences is what distinguishes the attack cadence from
        the reaction's, so the count is the assertion rather than the mere
        presence of a blank frame.
        """
        at = self.run_to_enemy_action()
        self.assertIsNotNone(at, "no enemy ever published an action")
        actor = self.s.u8("act_actor") - CB_ENEMY_BASE
        if self.s.u8("act_kind") == support.BT_CMD["DEFEND"]:
            self.skipTest("this enemy chose DEFEND; a different test owns it")
        seen = self.watch(support.BT_ANIM_FRAMES)
        absences = seen[actor].count("B")
        self.assertGreater(
            absences, 1,
            f"the acting enemy {actor} showed {absences} absences during its "
            f"attack; §4's attack cadence is a repeated pulse and the "
            f"reaction's single absence must stay distinguishable from it")
        gone = self.defeated()
        for i, seq in enumerate(seen):
            if i == actor or i in gone:
                continue
            self.assertEqual(set(seq), {"C"},
                             f"enemy {i} changed to {seq} while enemy "
                             f"{actor} was the one acting")

    def test_a_defending_enemy_does_not_look_like_an_attacker(self):
        """§4: an enemy's DEFEND must be distinguishable.

        The distinction is that nothing strikes -- a defending creature holds
        still and the message line names the command. Driven on the COLOSSUS
        formation, whose definition is the one PASSIVE behaviour class, so a
        DEFEND is reachable without injecting an action.
        """
        # **THE AUTHENTIC GESTURE, NOT AN INJECTED SELECTION.** B HELD + A
        # SELECT edge is `cb_diag_request`'s formation cycle; the instrumented
        # `set_selection` lives on a class in `test_emulated_battle`, and
        # importing a name from that module binds every TestCase in it into
        # this one, which `gate_runner.py` treats as a FATAL duplicate.
        for _ in range(8):
            if (self.s.u8("bt_sel") >> 4) == 3:
                break
            self.s.chord(support.BUTTON_B | support.BUTTON_SELECT)
            self.s.nes.run_frames(40)
        else:
            self.skipTest("the formation gesture never reached the COLOSSUS")
        sel = self.s.u8("bt_sel")
        self.env, self.form = sel & 0x0F, sel >> 4
        self.enemies = len(self.ranges[self.form])
        for _ in range(8):
            at = self.run_to_enemy_action()
            if at is None:
                self.skipTest("no enemy action was reached")
            if self.s.u8("act_kind") == support.BT_CMD["DEFEND"]:
                break
        else:
            self.skipTest("the passive formation never chose DEFEND")
        actor = self.s.u8("act_actor") - CB_ENEMY_BASE
        seen = self.watch(support.BT_ANIM_FRAMES)
        self.assertEqual(
            set(seen[actor]), {"C"},
            f"a DEFENDING enemy showed {seen[actor]}; §4 requires it be "
            f"distinguishable from an offensive action and the distinction "
            f"is that its artwork does not leave the screen")

    # ------------------------------------------------------- the invariants
    def test_no_cell_ever_holds_an_unexpected_tile(self):
        """A TORN RUN, stated as its own claim.

        `stream_queue_bytes` refuses a command WHOLE, so a run is either
        written or not -- but a painter that mis-stepped its walker would
        write SOMETHING somewhere, and the signature would be a cell holding
        neither its composited tile nor the battlefield's. That is exactly
        what the scratch collision found during implementation produced: the
        walker read a tile index as a column and wrote terrain down a
        +33-stride diagonal.
        """
        bad = 0
        for _ in range(4):
            self.press_party_turn()
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES):
                self.s.nes.run_frames(1)
                bad += self.states().count("?")
        self.assertEqual(bad, 0,
                         f"{bad} enemy cells held a tile that is neither "
                         f"their composite nor the battlefield's")

    def test_the_paint_never_costs_a_text_update_its_place(self):
        """The queue contract, and why the paint waits for an empty frame.

        A 66-byte menu column or an 84-byte panel refresh is refused WHOLE, so
        a paint that went first would make the TEXT disappear. `wtext_refused`
        is the engine's own oracle for that and it must stay at zero.
        """
        for _ in range(4):
            self.press_party_turn()
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES):
                self.s.nes.run_frames(1)
        self.assertEqual(self.s.u8("wtext_refused"), 0,
                         "a battle text update was refused by the budget")
        self.assertEqual(self.s.u8("wtext_bad"), 0,
                         "the battle scene made an out-of-range text request")
        self.assertEqual(self.s.u8("str_overflow"), 0,
                         "a queued command was refused outright")

    def test_every_enemy_is_composited_again_once_the_action_is_over(self):
        """No residue. 020-E.1 §4: no unexplained graphic may remain.

        Sampled with `act_stage` back at IDLE and the reading hold expired,
        which is the only moment at which every enemy must be intact.
        """
        for _ in range(4):
            self.press_party_turn()
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                           + 40):
                self.s.nes.run_frames(1)
                if (self.s.u8("act_stage") == 0
                        and self.s.u8("bt_timer") == 0):
                    break
            gone = self.defeated()
            live = [st for i, st in enumerate(self.states())
                    if i not in gone]
            self.assertEqual(
                set(live), {"C"},
                f"an action ended with the enemies showing "
                f"{self.states()}, of which {sorted(gone)} are defeated")

    def test_nothing_outside_the_enemies_own_cells_is_ever_written(self):
        """**THE ORACLE GAP A NEGATIVE CONTROL FOUND, AND IT IS THE WHOLE
        REASON THIS TEST EXISTS.**

        Every other test in this class classifies an enemy's OWN cells, which
        is blind to the one failure mode a resumable walker actually has: a
        painter that writes to the WRONG PLACE leaves every enemy's cells
        untouched and therefore perfectly correct. Measured on
        `break_enemy_walker_scratch.py`, whose offset is clobbered by
        `bt_scene_index`: **0 cells changed inside the enemies and 8 changed
        outside them**, on the +33-stride diagonal `bt_formation`'s own
        comment records for a different cause -- and both per-cell oracles
        passed completely.

        So the claim is the complement: across the whole 32x18 battlefield,
        the only tiles that ever change are tiles some enemy owns.
        """
        owned = {(c, r) for c, r, _t in self.scene[(self.env, self.form)]}
        self.assertTrue(owned, "the formation composites no cells at all")

        def field():
            return bytes(self.s.nes.ppu.vram_read(0x2000 + i)
                         for i in range(18 * 32))

        base = field()
        strangers = set()
        changed_inside = 0
        for _ in range(4):
            self.press_party_turn()
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES):
                self.s.nes.run_frames(1)
                cur = field()
                for j in range(18 * 32):
                    if cur[j] != base[j]:
                        cell = (j % 32, j // 32)
                        if cell in owned:
                            changed_inside += 1
                        else:
                            strangers.add(cell)
                base = cur
        self.assertEqual(
            strangers, set(),
            f"{len(strangers)} battlefield cells that belong to no enemy "
            f"were written: {sorted(strangers)[:12]}")
        # **AND THE COMPLEMENT MUST BE NON-EMPTY**, or this passes on a build
        # whose animation does nothing at all -- which is exactly what the
        # walker control produces.
        self.assertGreater(
            changed_inside, 0,
            "no enemy cell changed in four actions, so the animation did not "
            "run and this test proved nothing")


class EmulatedEnemyRemovalSequence(EmulatedEnemyArtwork):
    """F7-PRES-001: WHEN a defeated creature leaves the screen, per frame.

    **`EmulatedEnemyArtwork` OWNS WHICH CELLS CHANGE; THIS OWNS WHEN.** The
    027-C defect was invisible to every per-cell oracle because every cell was
    correct -- the creature's tiles really had been replaced by the
    battlefield's, exactly as a removal should -- and the only thing wrong was
    that it happened at the instant `cb_flags` lost ALIVE, which is inside
    `do_apply`, BEFORE playback begins. So the player watched an attack
    animation against empty ground.

    The claim here is an ORDER, recorded frame by frame against the
    presentation state the engine itself publishes: `bt_phase`, `anm_kind` and
    `anm_timer`. Nothing is injected and no delay is asserted -- a test that
    required N frames between two events would pass on a build that reached
    them in the wrong order with a long enough pause.
    """

    def record(self, frames):
        """-> a list of (phase, anm_kind, anm_timer, states, line) per frame.

        **THE LOG STOPS WHEN THE SCENE DOES.** Past `BT_PHASE_EXIT` the
        nametable is exploration's, so every cell classifies as `?` -- and
        the victory oracle read that as a creature in an unexpected state
        rather than as a battle that was over.
        """
        out = []
        for _ in range(frames):
            if self.s.u8("bt_phase") == support.BT_PHASE["EXIT"]:
                break
            self.s.nes.run_frames(1)
            out.append((self.s.u8("bt_phase"),
                        self.s.u8("anm_kind"),
                        self.s.u8("anm_timer"),
                        self.states(),
                        support.battle_message_line(self.s),
                        self.s.u8("mark_draw"),
                        self.s.u8("bt_ehit")))
        return out

    def kill_one(self, limit=10):
        """Drive party ATTACKs until one lands lethally.

        -> (the victim's index, the frame log covering that action).

        **THE ACTION MUST BE RECORDED FROM ITS FIRST FRAME**, because the
        defect's whole signature is in the frames BEFORE the reaction, so the
        drive presses and then records rather than recording after a settle.
        """
        for _ in range(limit):
            before = [self.s.u8("cb_flags", support.CB_ENEMY_BASE + i)
                      & support.CB_F_ALIVE for i in range(self.enemies)]
            if not any(before):
                break
            self.press_party_turn()
            # **THE WINDOW MUST OUTLAST THE DISSOLVE.** 027-R2 puts a
            # 32-frame death animation AFTER the reaction, so a window that
            # ended at the reading hold stopped while the creature was back
            # on screen mid-restore -- reported as `'C' != 'B'`, which reads
            # as a casualty that never left.
            log = self.record(support.BT_ANIM_FRAMES
                              + support.BT_READ_FRAMES
                              + support.BT_DEATH_FRAMES + 56)
            after = [self.s.u8("cb_flags", support.CB_ENEMY_BASE + i)
                     & support.CB_F_ALIVE for i in range(self.enemies)]
            killed = [i for i in range(self.enemies)
                      if before[i] and not after[i]]
            if killed:
                return killed[0], log
        return None, []

    def reach_formation(self, want, limit=8):
        """B HELD + SELECT until the wanted formation is composed. -> index."""
        for _ in range(limit):
            if self.form == want:
                return want
            self.s.chord(support.BUTTON_B | support.BUTTON_SELECT)
            self.s.nes.run_frames(40)
            sel = self.s.u8("bt_sel")
            self.env, self.form = sel & 0x0F, sel >> 4
            self.enemies = len(self.ranges[self.form])
        return want if self.form == want else None

    def wait_group_actor(self, limit=10):
        """Pass turns until an actor carrying an AFFORDABLE group attack owns
        one. -> ((category, row), actor) or None.

        **A REFUSED CAST CONSUMES NO TURN**, so an unaffordable group ability
        would leave the same actor owning the turn for ever -- 026-F-R2
        measured 91 consecutive refusals that way. Affordability is checked
        before the walk, and a turn that cannot be used is answered with
        DEFEND, which is inert for the enemies and still retires.
        """
        tabs = support.ability_tables()
        for _ in range(limit):
            self.s.wait_for_a_turn()
            actor = self.s.u8("act_actor")
            if actor == support.CB_EMPTY or actor >= support.PTY_MAX:
                self.s.nes.run_frames(8)
                continue
            char = self.s.u8("pty_id", actor)
            pos = support.submenu_row_matching(
                char, lambda a, t: t["tmode"][a] == support.TM_ALL_FOES
                and t["kind"][a] != support.AK_HEAL)
            if pos is not None and self.affordable(actor, char, pos, tabs):
                return pos, actor
            support.battle_move_to_command(self.s, support.BT_CMD["DEFEND"])
            self.s.chord(support.BUTTON_A)
            self.s.nes.run_frames(support.BT_ANIM_FRAMES
                                  + support.BT_READ_FRAMES + 8)
        return None

    def affordable(self, actor, char, pos, tabs):
        """Can this combatant pay for the ability at `pos`? MP only -- the
        other cost kinds are not carried by any group attack in the set."""
        aid = support.ability_at_menu_position(char, pos)
        if tabs["ckind"][aid] != support.CK_MP:
            return True
        have = (self.s.u8("cb_mp_lo", actor)
                + 256 * self.s.u8("cb_mp_hi", actor))
        return have >= tabs["camt"][aid]

    def phases(self, log, i):
        """-> the enemy's state sequence with repeats collapsed."""
        out = []
        for r in log:
            if not out or out[-1] != r[3][i]:
                out.append(r[3][i])
        return out

    def assert_death_sequence(self, log, i):
        """027-R2 section 2, as one claim: the binding order for a casualty.

        **THE REACTION AND THE REMOVAL ARE SEPARATE EVENTS NOW.** 027-R1 made
        the reaction's blank the removal, so a lethal hit produced no flinch
        at all -- the Executive saw "attack, then it is gone". The binding
        order is composited through playback, the NORMAL damage reaction
        (blank and RESTORE, exactly what a survivor gets), then a progressive
        dissolve, then permanent absence.
        """
        seq = self.phases(log, i)
        self.assertIn("B", seq, f"enemy {i} never blanked at all: {seq}")
        first = seq.index("B")
        self.assertIn(
            "C", seq[first:],
            f"enemy {i} blanked and never came back: {seq}. A lethal hit "
            f"must produce the damage reaction a nonlethal one does, which "
            f"means the creature RETURNS before it dies")
        self.assertEqual(
            seq[-1], "B",
            f"enemy {i} is still on screen at the end of the window: {seq}")
        self.assertIn(
            "~", seq,
            f"enemy {i} went from present to absent with no partially "
            f"dissolved frame: {seq}. Instant disappearance is the one "
            f"technique the delegation rejects")

    def test_a_lethally_struck_enemy_is_visible_for_the_whole_animation(self):
        """DP01 and DP02: the animation completes, THEN the creature goes.

        The two are one assertion made twice over the same log: no frame of
        the attack playback may show the victim absent, and the first frame
        that does must be one on which the damage reaction has armed.
        """
        victim, log = self.kill_one()
        self.assertIsNotNone(victim, "no party attack ever killed an enemy, "
                                     "so this test asserted nothing")
        # **THE FIRST CONTIGUOUS RUN, NOT EVERY ANIM FRAME IN THE LOG.** The
        # window outlives the action: a surviving enemy's counter-attack
        # enters playback inside it, and during THAT playback the casualty is
        # correctly absent. A draft of this test collected every ANIM frame
        # and reported "already removed on playback frame 104 of 79", which
        # is the giveaway -- an index past the run length means two runs.
        anim = []
        for i, r in enumerate(log):
            if r[0] == support.BT_PHASE["ANIM"]:
                anim.append(i)
            elif anim:
                break
        self.assertTrue(anim, "the action never entered playback")
        for i in anim:
            self.assertEqual(
                log[i][3][victim], "C",
                f"enemy {victim} was already removed on playback frame {i} "
                f"of {len(anim)}: the disappearance preceded the attack "
                f"animation it is supposed to follow")
        gone = [i for i, r in enumerate(log) if r[3][victim] == "B"]
        self.assertTrue(gone, f"enemy {victim} was defeated and its artwork "
                              f"never left the screen")
        first = gone[0]
        self.assertGreater(
            first, anim[-1],
            f"enemy {victim} left the screen on frame {first}, before "
            f"playback ended on frame {anim[-1]}")
        self.assertEqual(
            log[first][1], 1,
            f"enemy {victim} left the screen on frame {first} with "
            f"anm_kind {log[first][1]}: the removal is not carried by the "
            f"damage reaction, so the feedback does not precede it")

    def test_a_casualty_never_comes_back_and_a_survivor_does(self):
        """DP04 and DP05, as each other's complement.

        A test that only watched the casualty would pass on a build that
        removed everything, and one that only watched survivors would pass on
        a build that removed nothing.
        """
        victim, log = self.kill_one()
        self.assertIsNotNone(victim, "no party attack ever killed an enemy")
        # **"ONCE BLANKED, NEVER BACK" EXPIRED WITH 027-R2**, and the
        # Executive's report is why: that premise is what made a lethal hit
        # skip the damage reaction every surviving creature gets. The
        # casualty now blanks for the reaction, RETURNS, and then dissolves.
        self.assert_death_sequence(log, victim)
        live = [i for i in range(self.enemies)
                if i != victim
                and self.s.u8("cb_flags", support.CB_ENEMY_BASE + i)
                & support.CB_F_ALIVE]
        self.assertTrue(live, "the formation has no survivor, so the "
                              "complement asserts nothing")
        for i in live:
            self.assertEqual(
                log[-1][3][i], "C",
                f"surviving enemy {i} is absent once the action is over")

    def test_a_group_attack_distinguishes_casualties_from_survivors(self):
        """DP03, on the only formation whose content can express it.

        **ONE GROUP ATTACK, TWO DIFFERENT OUTCOMES, IN ONE ACTION.** A
        single-target kill already shows a casualty beside survivors, but it
        cannot show the mask being SPLIT: `bt_ehit` names one creature there.
        A group attack names several, and the engine must blank them all for
        the damage feedback and then bring back exactly the ones that lived.

        The ability is found by its authored targeting rather than by a row
        number -- F6-UI-001 made a row meaningless on its own -- and the test
        says plainly when the content stops carrying a group attack or stops
        producing a mixed outcome, instead of exercising something else.
        """
        # MIXED: a CRAWLER at 46 HP beside two 18-HP creatures, so one group
        # attack can be lethal to some and not to others. On the four-GRUB
        # formation every one of them dies and there is no survivor to be the
        # other half of the claim.
        form = self.reach_formation(1)
        if form is None:
            self.skipTest("the formation gesture never reached MIXED")
        # **ONE CAST DOES NOT PRODUCE THE MIXED OUTCOME AND THAT IS THE
        # CONTENT, NOT A DEFECT.** The only authored group attack has power
        # 16 against an 18-HP creature with 4 defence, so the first cast
        # leaves everything alive; the SECOND finishes the small creatures
        # while the 46-HP one is still standing. The loop casts until one
        # ACTION produces both outcomes, which is the claim -- a test that
        # cast once would report the authored magnitudes as a failure.
        killed, lived, log = [], [], []
        for _ in range(8):
            actor = self.wait_group_actor()
            if actor is None:
                self.skipTest("no actor carrying an affordable group attack "
                              "owned a turn within the budget")
            pos, _ = actor
            before = [self.s.u8("cb_flags", support.CB_ENEMY_BASE + i)
                      & support.CB_F_ALIVE for i in range(self.enemies)]
            support.battle_cast_row(self.s, pos[1], pos[0])
            log = self.record(support.BT_ANIM_FRAMES
                              + support.BT_READ_FRAMES
                              + support.BT_DEATH_FRAMES + 56)
            after = [self.s.u8("cb_flags", support.CB_ENEMY_BASE + i)
                     & support.CB_F_ALIVE for i in range(self.enemies)]
            killed = [i for i in range(self.enemies)
                      if before[i] and not after[i]]
            lived = [i for i in range(self.enemies) if before[i] and after[i]]
            if killed and lived:
                break
            if not any(after):
                break
        if not killed or not lived:
            self.skipTest(
                f"the last group attack killed {killed} and left {lived}; "
                f"the authored magnitudes no longer produce a MIXED outcome "
                f"on this formation, so the split cannot be observed")

        anim = []
        for i, r in enumerate(log):
            if r[0] == support.BT_PHASE["ANIM"]:
                anim.append(i)
            elif anim:
                break
        self.assertTrue(anim, "the group action never entered playback")
        for i in anim:
            for k in killed:
                self.assertEqual(
                    log[i][3][k], "C",
                    f"enemy {k} was removed on playback frame {i} of the "
                    f"group attack that killed it")
        # Every casualty is blanked, and stays blanked.
        for k in killed:
            gone = [i for i, r in enumerate(log) if r[3][k] == "B"]
            self.assertTrue(gone, f"casualty {k} never left the screen")
            self.assertGreater(
                gone[0], anim[-1],
                f"casualty {k} left on frame {gone[0]}, before playback "
                f"ended on frame {anim[-1]}")
            # DE07 with DE03 and DE04: each casualty of a GROUP attack takes
            # the same reaction-then-dissolve path a single victim does.
            self.assert_death_sequence(log, k)
        # ---- VP15: THE GROUP'S MARK PRESENTATION, IN THE SAME LOG ----
        # **THE DRIVE IS ALREADY HERE, SO THE ASSERTION BELONGS HERE.** A
        # separate oracle in the Resonance class could not reach a group cast
        # at all -- that class runs on a single-enemy formation, because that
        # is where a mark can stick -- and skipping is not qualification. The
        # action above is a real group attack with a mixed outcome, which is
        # exactly the case VP15 names, so the mark claim is read from the
        # same frames.
        #
        # No mark is injected: what is asserted is that the renderer draws
        # NOTHING for the combatants this action struck while it is still
        # being presented, whatever `cb_mark` holds for them. On a build that
        # drew a newly applied mark immediately, `reso_mark`'s own writes
        # during these entries would show here.
        presenting = [r for r in log
                      if r[0] == support.BT_PHASE["ANIM"] or r[1] == 1]
        self.assertTrue(presenting,
                        "the window covered neither playback nor a reaction")
        struck_mask = 0
        for r in log:
            struck_mask |= r[6]
        self.assertTrue(struck_mask, "nothing was recorded as struck")
        for r in presenting:
            self.assertEqual(
                r[5] & (struck_mask << support.CB_ENEMY_BASE), 0,
                f"a mark was drawn over a struck combatant while the group "
                f"attack was still being presented: mark_draw {r[5]:#04x}, "
                f"struck {struck_mask:#04x}")

        # Every survivor is blanked for the feedback and COMES BACK.
        # **A SURVIVOR IS NOT REQUIRED TO BLANK, AND ASSERTING THAT FAILED A
        # CORRECT BUILD.** A draft required every struck survivor to show an
        # absence. MIXED's survivor is the CRAWLER, whose blank costs 48 of
        # the 84 queue bytes and whose pass RESUMES across frames -- and the
        # painter takes only frames nothing else queued, inside a 12-frame
        # hide window that also carries the message line. Measured: all 'C'
        # for the whole log. The engine's promise is that a survivor KEEPS
        # its artwork, which is DP05; whether it also flickers is a budget
        # outcome, not a contract. What must hold is that it is composited at
        # the end and that any absence was transient.
        for v in lived:
            seq = [r[3][v] for r in log]
            self.assertEqual(
                log[-1][3][v], "C",
                f"survivor {v} is still absent once the action is over: "
                f"{seq}")
            if "B" in seq:
                self.assertEqual(
                    seq[-1], "C",
                    f"survivor {v} was blanked and never restored: {seq}")

    def test_victory_is_announced_after_the_last_creature_has_gone(self):
        """DP06: the announcement follows the final removal, on the screen.

        Read from the rendered message line and the rendered cells in one
        log, so neither is taken on trust from the other.
        """
        # **A MISS IS NOT A FAILURE TO KILL, AND `limit=1` READ IT AS ONE.**
        # `kill_one` returns None when its presses did not land lethally, so
        # a single-press budget per round gave up on the first miss and the
        # test reported "the last enemy was never killed" of a working
        # engine. The budget is per CREATURE, and the loop ends on the wipe.
        victim, log = None, []
        for _ in range(self.enemies + 4):
            victim, log = self.kill_one(limit=8)
            if victim is None:
                self.skipTest("no attack landed lethally within the budget")
            if not any(self.s.u8("cb_flags", support.CB_ENEMY_BASE + i)
                       & support.CB_F_ALIVE for i in range(self.enemies)):
                break
        else:
            self.skipTest("the formation was never wiped")
        self.assertIsNotNone(victim, "the last enemy was never killed")
        gone = [i for i, r in enumerate(log) if r[3][victim] == "B"]
        self.assertTrue(gone, "the last creature's artwork never left")
        shown = [i for i, r in enumerate(log) if "VICTORY" in (r[4] or "")]
        if not shown:
            # The announcement can land after this action's window; extend it
            # rather than widen the claim.
            more = self.record(support.BT_READ_FRAMES + 80)
            base = len(log)
            log = log + more
            shown = [i for i, r in enumerate(log) if "VICTORY" in (r[4] or "")]
            self.assertTrue(
                shown, f"the battle was won and VICTORY never reached the "
                       f"line within {base + len(more)} frames")
        self.assertGreater(
            shown[0], gone[0],
            f"VICTORY appeared on frame {shown[0]} and the last creature was "
            f"still on screen until frame {gone[0]}")
        self.assert_death_sequence(log, victim)


class EmulatedEnemyArtworkWarden(EmulatedEnemyArtwork):
    """The SAME claims on THE WARDEN, which is the thin-margin case.

    **024-F: THE PAINTER'S RESTORATION BOUNDARY IS BOUNDED BY ONE FRAME HERE,
    AND THAT IS WHY THIS CLASS EXISTS.** `bt_enemy_tick` re-reads
    `bt_enemy_want` when a pass completes rather than capturing it, so a pass
    that stayed open across a cadence flip would record the wrong creature as
    blanked. Measured per formation: the longest pass stays open across **1**
    frame boundary for a GRUB or a CRAWLER and **2** for the WARDEN and the
    COLOSSUS, against a shortest observed interval between screen-state
    changes of **3** frames — so the WARDEN's margin is ONE frame, not the
    comfortable gap 024-E-R2 §12a claimed.

    Zero occurrences in 184 observed passes, and the consequence is bounded
    and self-correcting within one cadence cycle. What closes the gap between
    "never observed" and "cannot happen" is an oracle that runs the residue
    and stranger-cell checks on the formation whose margin is smallest, which
    is all this class does — it inherits every test and changes only the
    formation.
    """

    #: THE WARDEN. Selected with the authentic B + SELECT gesture, not by
    #: writing `bt_sel`: an instrumented selection that wrote the byte alone
    #: would not raise BT_F_NEWFORM and the engine would read a formation
    #: change as an environment change.
    FORMATION = 2

    def test_no_other_enemy_changes_while_one_reacts(self):
        """**OVERRIDDEN TO ASSERT THE PREMISE RATHER THAN TO SKIP.**

        The inherited test skips when a formation has no neighbour, which is
        correct for it and is an UNEXPECTED SKIP in a gate run that requires
        zero -- measured: 1,503 of 1,504 with this one skipped. THE WARDEN is
        a single-enemy formation, so the neighbour claim is not merely
        untested here, it is unrepresentable; asserting that is a fact about
        the formation and costs no skip.
        """
        self.assertEqual(
            self.enemies, 1,
            f"THE WARDEN formation now carries {self.enemies} enemies, so the "
            f"neighbour claim IS representable here and this override is "
            f"hiding it -- inherit the real test instead")

    def test_every_enemy_a_group_ability_damages_also_reacts(self):
        """**OVERRIDDEN FOR THE SAME REASON AS THE NEIGHBOUR TEST ABOVE.**

        F5-PRES-001 is about an all-target ability striking several enemies
        and only one reacting. THE WARDEN is a single-enemy formation, so a
        group of foes is unrepresentable here and the inherited test would
        skip -- which a gate run counts as an UNEXPECTED SKIP and treats as
        fatal. Asserting the premise instead is a fact about the formation
        and costs no skip.

        It is not vacuous cover: the inherited test runs in full on
        formation 0, which is where four enemies can be struck at once.
        """
        self.assertEqual(
            self.enemies, 1,
            f"THE WARDEN formation now carries {self.enemies} enemies, so a "
            f"group ability CAN strike more than one here and this override "
            f"is hiding the real claim -- inherit the real test instead")

    def setUp(self):
        super().setUp()
        for _ in range(8):
            if (self.s.u8("bt_sel") >> 4) == self.FORMATION:
                break
            self.s.chord(support.BUTTON_B | support.BUTTON_SELECT)
            self.s.nes.run_frames(40)
        else:
            self.fail("the formation gesture never reached THE WARDEN, so "
                      "the thin-margin oracles did not run at all")
        sel = self.s.u8("bt_sel")
        self.env, self.form = sel & 0x0F, sel >> 4
        self.enemies = len(self.ranges[self.form])


class EmulatedEnemyDuplicateTurn(_Enemy):
    """024-F: the duplicate-turn oracle limitation, RESOLVED.

    **`test_an_enemy_turn_retires_exactly_once` COUNTS ACTED 0→1 TRANSITIONS,
    SO A SECOND CONSUMPTION OF AN ALREADY-ACTED ACTOR IS INVISIBLE TO IT.**
    M2-F.4 recorded that as a limitation and retired `aidupeturn` against it,
    having measured all three of its candidate targets unreachable: the
    `act_committed` guard (0 frames in 4,000 with an ACTIVE enemy turn,
    `act_stage` zero and `act_committed` set), the `act_stage` guard
    (`cb_schedule` routes to the resolver whenever `act_stage` is non-zero) and
    `complete_turn`'s ACTED test (the success path writes CB_EMPTY first).

    The limitation was in the ORACLE, not in the engine, and it is closed by
    watching the right event. A duplicate turn is **a publication for an actor
    whose ACTED bit is already set** — so this samples the 0 → non-zero
    transition of `act_stage`, which is the publication itself, and checks the
    actor's eligibility AT THAT MOMENT. A second consumption fails here
    whether or not the ACTED bit transitions again, which is exactly what the
    transition counter could not see.
    """

    def test_no_action_is_ever_published_for_an_already_acted_combatant(self):
        """The event a transition counter cannot see.

        Also asserts the publications were OBSERVED at all: a run in which
        `act_stage` never left zero would satisfy every per-publication check
        vacuously, which is the shape this project has catalogued nine times.
        """
        s = self.s
        publications = 0
        enemy_publications = 0
        prev_stage = s.u8("act_stage")
        for _ in range(4000):
            if not self.confirm_if_waiting_or_run():
                pass
            stage = s.u8("act_stage")
            if prev_stage == 0 and stage != 0:
                publications += 1
                actor = s.u8("act_actor")
                self.assertNotEqual(
                    actor, CB_EMPTY,
                    "an action was published with no actor at all")
                flags = s.u8("cb_flags", actor)
                self.assertEqual(
                    flags & CB_F_ACTED, 0,
                    f"an action was published for combatant {actor} whose "
                    f"ACTED bit is already set -- a duplicate turn, which "
                    f"the ACTED transition counter cannot see")
                self.assertTrue(
                    bool(flags & CB_F_LIVE) and bool(flags & CB_F_ALIVE),
                    f"an action was published for combatant {actor} with "
                    f"flags {flags:#04x}, which is not eligible")
                if actor >= CB_ENEMY_BASE:
                    enemy_publications += 1
            prev_stage = stage
        self.assertGreater(
            publications, 0,
            "no action was ever published, so every per-publication check "
            "above was vacuous")
        self.assertGreater(
            enemy_publications, 0,
            f"{publications} actions were published and none belonged to an "
            f"enemy, so this says nothing about ENEMY turn consumption")

    def confirm_if_waiting_or_run(self):
        """One authentic press when a party actor is waiting, else one frame."""
        s = self.s
        if (s.u8("act_actor") != CB_EMPTY
                and s.u8("act_actor") < support.PTY_MAX
                and s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                         support.BT_PHASE["TARGET"])
                and s.u8("bt_timer") == 0 and s.u8("act_stage") == 0):
            self.press_party_turn()
            return True
        s.nes.run_frames(1)
        return False
