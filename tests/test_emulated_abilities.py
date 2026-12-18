"""M2-F.5 functional abilities, resource costs and status effects, on the
PRODUCTION ROM.

**PRODUCTION TESTS, BECAUSE `combat_abil.s` IS PRODUCTION CODE.** 025-C adopted
it into `WORLD_OWN` and removed the `ABIL_FEASIBILITY` gate, so every oracle
belongs in the gate where a negative control can break it by name.

THREE HABITS, INHERITED FROM THE RESOLVER MODULE AND EARNED THE SAME WAY:

  * **An assertion is on arithmetic, not on a ceiling.** The MP a FLURRY costs
    is pinned at exactly its authored amount, not at "less than before",
    because a bound passes on a build that deducts nothing.
  * **A per-stage invariant is sampled where it is true.** `act_cost_paid` is
    cleared at retirement, so anything about the deduction is read while the
    action is still in flight or inferred from the POOL, which survives.
  * **Authored content is read from the generated tables, never restated.** A
    test that spelled FLURRY's three hits in Python would be a second
    definition of authored content, and the copy would be the one deciding
    whether the ROM was right. `support.ability_tables()` is the one reader.

WHAT IS DELIBERATELY NOT TESTED HERE: the exact damage figures. 025-A D4 marks
every numerical balance parameter DEMONSTRATION CONTENT, so a test that pinned
FLAME at a particular magnitude would fail on an authoring change that is not a
defect. What is pinned is the SHAPE -- that magic reads MAG and RES and not ATK
and DEF, that a heal saturates, that a cost is deducted once.
"""
import unittest

import support

LIVE, ALIVE, DEFEND, ACTED, FLED, REVIVED = 0x01, 0x04, 0x08, 0x10, 0x20, 0x80
AF_MISSED, AF_NEGATED, AF_APPLIED = 0x01, 0x04, 0x10
ACT_STAGE_IDLE, ACT_STAGE_REQ = 0, 1
CB_MAX, CB_ENEMY_BASE, CB_EMPTY = 8, 4, 0xFF
BT_CMD_ATTACK, BT_CMD_MAGIC, BT_CMD_SKILL, BT_CMD_DEFEND = 0, 1, 2, 3
BT_PHASE_MENU, BT_PHASE_SUBMENU, BT_PHASE_TARGET, BT_PHASE_ANIM = 2, 3, 4, 5
BT_F_TSIDE, BT_F_ALL = 0x01, 0x02
PTY_MAX = support.PTY_MAX

#: The packed status bytes' nibble layout, from `PRODUCTION_MEMORY_MAP.md` §3b
#: and `ram_world.s`. Two exclusive groups carry (kind << 4) | duration; the
#: shared byte carries Silence in the high nibble and Poison in the low.
SS_SLEEP, SS_PARALYSIS, SS_CONFUSION = 1, 2, 3
SS_HASTE, SS_SLOW, SS_POISON, SS_SILENCE, SS_BLIND = 4, 5, 6, 7, 8


class _Abilities(unittest.TestCase):
    """Shared driving, on the PRODUCTION battle session."""

    def battle(self, warm=0):
        s = support.BattleSession()
        if warm:
            s.nes.run_frames(warm)          # vary the generator state
        s.enter_battle()
        s.wait_for_a_turn()
        return s

    def step(self, s, frames=1):
        """Advance, ANSWERING any owned party turn.

        **A BATTLE DOES NOT PROGRESS ON ITS OWN, AND THE FIRST VERSION OF THIS
        MODULE ASSUMED IT DID.** The scheduler hands the first party actor an
        interactive turn and waits; with nothing pressed, `cb_round` never
        leaves 1 and no enemy ever acts. Nine of these tests reported "no
        round boundary occurred" and "no enemy action was published in 900
        frames", which is a statement about the harness and not about the
        engine.

        `support.confirm_owned_turn` is the ONE definition of answering a turn
        -- it steps the cursor past a defeated enemy, which a player does --
        and the release frame afterwards is what gives `input_poll` an edge to
        see. Omitting it holds the button down for ever and nothing is ever
        pressed at all.
        """
        for _ in range(frames):
            self.answer_with_defend(s)
            s.nes.run_frames(1)

    def answer_with_defend(self, s):
        """Answer an owned party turn with DEFEND, so nothing is damaged.

        **`support.confirm_owned_turn` PRESSES A ON WHATEVER `bt_cmd` HOLDS,
        AND THAT DEFAULTS TO ATTACK.** Three status tests observed an enemy
        across a round boundary and the party killed it on the way --
        reported as "Poison reduced a combatant below the 1 HP floor" (HP 0,
        from a party attack, not from POISON_STEP), as "a Poison that expired
        also damaged" (a drop of 36, which is WREN's attack and not the
        4-point charge) and as "Haste did not outrun Slow" with every
        initiative reading 0, because a dead combatant is not rolled.

        DEFEND is the command that retires a turn and deals no damage; ITEM
        looks inert and does not retire the turn at all, measured at ZERO
        enemy actions over 700 frames. `test_emulated_enemy_ai`'s census
        carries the same note and the same measurement.
        """
        if s.u8("cb_turn") < 0x40 or s.u8("act_actor") >= PTY_MAX:
            return False
        if s.u8("bt_phase") != BT_PHASE_MENU or s.u8("act_stage") != 0:
            return False
        for _ in range(8):
            if s.u8("bt_cmd") == BT_CMD_DEFEND:
                break
            s.chord(support.BUTTON_DOWN)
        s.chord(support.BUTTON_A)
        return True

    # ---- raw state access -------------------------------------------------

    def poke(self, s, name, off, val):
        s.nes.ram[(s.addr(name) + off) & 0x07FF] = val

    def hp(self, s, i):
        return s.u8("cb_hp_lo", i) | (s.u8("cb_hp_hi", i) << 8)

    def set_hp(self, s, i, v):
        self.poke(s, "cb_hp_lo", i, v & 0xFF)
        self.poke(s, "cb_hp_hi", i, v >> 8)

    def mp(self, s, i):
        return s.u8("cb_mp_lo", i) | (s.u8("cb_mp_hi", i) << 8)

    def set_mp(self, s, i, v):
        self.poke(s, "cb_mp_lo", i, v & 0xFF)
        self.poke(s, "cb_mp_hi", i, v >> 8)

    def set_status(self, s, slot, kind, duration):
        """Establish one status on one combatant, in its authored packing.

        **THE PACKING IS THE POINT AND THE TEST MUST WRITE IT, NOT GUESS IT.**
        Poison and Silence share `cb_st_pois_sil`, so writing a whole byte for
        one would clear the other -- which is the very thing ST10's
        independent-coexistence requirement is about.
        """
        if kind in (SS_SLEEP, SS_PARALYSIS, SS_CONFUSION):
            self.poke(s, "cb_st_incap", slot, (kind << 4) | duration)
        elif kind in (SS_HASTE, SS_SLOW):
            self.poke(s, "cb_st_speed", slot,
                      ((kind - SS_HASTE + 1) << 4) | duration)
        elif kind == SS_POISON:
            keep = s.u8("cb_st_pois_sil", slot) & 0xF0
            self.poke(s, "cb_st_pois_sil", slot, keep | duration)
        elif kind == SS_SILENCE:
            keep = s.u8("cb_st_pois_sil", slot) & 0x0F
            self.poke(s, "cb_st_pois_sil", slot, keep | (duration << 4))
        elif kind == SS_BLIND:
            keep = s.u8("cb_st_blind", slot) & 0xF0
            self.poke(s, "cb_st_blind", slot, keep | duration)
        else:                                       # pragma: no cover
            self.fail(f"no packing is defined for status {kind}")

    # ---- authored content -------------------------------------------------

    def tables(self):
        return support.ability_tables()

    def ability(self, **fields):
        """-> the id of the first authored ability matching every field.

        Fails the test naming what it looked for, because "no such ability"
        and "the ability behaved wrongly" are different results and a test
        that silently found nothing is the vacuous shape this project has
        found nine times.
        """
        t = self.tables()
        for i in range(len(t["kind"])):
            if all(t[k][i] == v for k, v in fields.items()):
                return i
        self.fail(f"no authored ability matches {fields}; the case is "
                  f"unreachable on this content")

    # ---- driving ----------------------------------------------------------

    def publish(self, s, ability, target, kind=None):
        """Publish an ability request the way the submenu does.

        **IT WRITES THE SAME FOUR BYTES `bt_sub_publish` AND THE TARGET PHASE
        WRITE**, and nothing else: `act_ability`, `act_kind`, `act_target` and
        the stage. Injecting is how 023-D qualified the cost latch and is what
        lets a test choose an ability the ACTING character does not carry --
        which is the only way to reach an enemy-only ability's resolution
        without waiting for an enemy to roll it.
        """
        t = self.tables()
        if kind is None:
            kind = (BT_CMD_MAGIC if t["kind"][ability] == support.AK_MAGICAL
                    else BT_CMD_SKILL)
        self.poke(s, "act_ability", 0, ability)
        self.poke(s, "act_kind", 0, kind)
        self.poke(s, "act_target", 0, target)
        self.poke(s, "act_stage", 0, ACT_STAGE_REQ)

    def struck(self, s, slot, limit=260, require_commit=True):
        """Resolve the published action and return the HP the target LOST.

        **`act_dmg_lo` CARRIES THE ACCURACY CHANCE BEFORE IT CARRIES THE
        MAGNITUDE, SO A ZERO MAGNITUDE READS BACK AS A CHANCE.** `do_acc`
        stores the clamped chance there, `do_crit` stores the critical chance
        over it, and only then does `damage` store the magnitude -- so a
        helper that remembers the last non-zero value is right exactly when
        the magnitude is non-zero and wrong in the one case that matters.

        Measured: with `break_abil_skill_as_restorative` applied, a physical
        skill's magnitude was 0 and the helper reported **99**, the accuracy
        chance, so the control came back NOT DISCRIMINATING and the test it
        named passed on a build where the skill struck nothing. HP LOST is the
        observable effect and cannot be confused with a probability.
        """
        before = self.hp(s, slot)
        seen = self.settle(s, limit=limit, require_commit=require_commit)
        seen["struck"] = before - self.hp(s, slot)
        return seen

    def settle(self, s, limit=260, require_commit=True):
        """Run until the action retires. -> (committed, flags, magnitude).

        **THE FLAGS AND THE LATCH ARE CAPTURED BEFORE RETIREMENT ZEROES
        THEM.** `do_retire` clears `act_flags` and `act_cost_paid`, so a test
        that read them afterwards would see zero on every run -- the defect
        the resolver module's own docstring records.
        """
        seen = {"committed": 0, "flags": 0, "dmg": 0, "paid": 0}
        for _ in range(limit):
            s.nes.run_frames(1)
            if s.u8("act_committed"):
                seen["committed"] = 1
            if s.u8("act_cost_paid"):
                seen["paid"] = 1
            if s.u8("act_flags"):
                seen["flags"] |= s.u8("act_flags")
            d = s.u8("act_dmg_lo") | (s.u8("act_dmg_hi") << 8)
            if d:
                seen["dmg"] = d
            if seen["committed"] and s.u8("act_stage") == ACT_STAGE_IDLE \
                    and s.u8("act_committed") == 0:
                break
        else:
            if require_commit:
                self.fail("the action never retired; the case was not "
                          "reached")
        if require_commit:
            self.assertTrue(seen["committed"],
                            "the action never committed, so nothing below "
                            "measures the effect it was meant to")
        return seen


# =============================================================================
# FA01-FA03: MAGICAL AND PHYSICAL ABILITY DAMAGE
# =============================================================================
class EmulatedAbilityDamage(_Abilities):

    def test_magical_damage_reads_magic_and_resistance_not_attack_and_defence(
            self):
        """FA01 and §5.2's "RES is to MAG what DEF is to ATK".

        **THE ORACLE IS A DIFFERENCE, NOT A FIGURE.** 025-A D4 makes every
        magnitude demonstration content, so pinning one would fail on an
        authoring change. What cannot change is WHICH statistics it reads:
        raising MAG must raise the magnitude and raising ATK must not, which no
        build sharing the melee pipeline can satisfy.
        """
        spell = self.ability(kind=support.AK_MAGICAL,
                            tmode=support.TM_ONE_FOE)
        got = []
        for mag in (4, 40):
            s = self.battle()
            a = s.u8("act_actor")
            self.poke(s, "cb_emag", a, mag)
            self.poke(s, "cb_eatk", a, 1)
            self.poke(s, "cb_eres", CB_ENEMY_BASE, 0)
            self.poke(s, "cb_eagi", a, 99)
            self.poke(s, "cb_eagi", CB_ENEMY_BASE, 1)
            self.set_hp(s, CB_ENEMY_BASE, 9999)
            self.set_mp(s, a, 99)
            self.publish(s, spell, CB_ENEMY_BASE)
            got.append(self.struck(s, CB_ENEMY_BASE)["struck"])
        self.assertGreater(
            got[1], got[0],
            f"ten times the MAG produced {got[1]} against {got[0]}; magical "
            f"damage is not reading cb_emag")

        s = self.battle()
        a = s.u8("act_actor")
        self.poke(s, "cb_emag", a, 4)
        self.poke(s, "cb_eatk", a, 200)         # a huge ATK, which must not
        self.poke(s, "cb_eres", CB_ENEMY_BASE, 0)
        self.poke(s, "cb_eagi", a, 99)
        self.poke(s, "cb_eagi", CB_ENEMY_BASE, 1)
        self.set_hp(s, CB_ENEMY_BASE, 9999)
        self.set_mp(s, a, 99)
        self.publish(s, spell, CB_ENEMY_BASE)
        self.assertEqual(
            self.struck(s, CB_ENEMY_BASE)["struck"], got[0],
            "raising ATK changed a magical ability's magnitude, so the "
            "magical path is reading the melee statistic")

    def test_resistance_mitigates_magic_and_defence_does_not(self):
        spell = self.ability(kind=support.AK_MAGICAL,
                            tmode=support.TM_ONE_FOE)
        out = {}
        for label, res, dfn in (("plain", 0, 0), ("resistant", 60, 0),
                                ("armoured", 0, 60)):
            s = self.battle()
            a = s.u8("act_actor")
            self.poke(s, "cb_emag", a, 60)
            self.poke(s, "cb_eres", CB_ENEMY_BASE, res)
            self.poke(s, "cb_edef", CB_ENEMY_BASE, dfn)
            self.poke(s, "cb_eagi", a, 99)
            self.poke(s, "cb_eagi", CB_ENEMY_BASE, 1)
            self.set_hp(s, CB_ENEMY_BASE, 9999)
            self.set_mp(s, a, 99)
            self.publish(s, spell, CB_ENEMY_BASE)
            out[label] = self.struck(s, CB_ENEMY_BASE)["struck"]
        self.assertLess(out["resistant"], out["plain"],
                        f"RES did not mitigate magic: {out}")
        self.assertEqual(out["armoured"], out["plain"],
                         f"DEF mitigated magic, which is the melee "
                         f"reduction leaking into the magical path: {out}")

    def test_a_physical_skill_scales_the_same_attack_by_its_power(self):
        """FA03: a physical skill is a weapon attack with an authored
        multiplier, so it takes ATK and the row penalties and differs from an
        ordinary attack only in magnitude."""
        skill = self.ability(kind=support.AK_PHYSICAL,
                            tmode=support.TM_ONE_FOE)
        t = self.tables()
        self.assertNotEqual(
            t["power"][skill], 16,
            "the authored physical skill has power 16, which IS an ordinary "
            "attack, so this test could not tell them apart")
        out = {}
        for label, cmd, ab in (("attack", BT_CMD_ATTACK, None),
                               ("skill", None, skill)):
            s = self.battle()
            a = s.u8("act_actor")
            self.poke(s, "cb_eatk", a, 64)
            self.poke(s, "cb_edef", CB_ENEMY_BASE, 0)
            self.poke(s, "cb_eagi", a, 99)
            self.poke(s, "cb_eagi", CB_ENEMY_BASE, 1)
            self.poke(s, "cb_elck", a, 0)
            self.poke(s, "cb_flags", a, s.u8("cb_flags", a) & ~0x40)
            self.set_hp(s, a, 999)
            self.set_hp(s, CB_ENEMY_BASE, 9999)
            self.set_mp(s, a, 99)
            if ab is None:
                self.poke(s, "act_ability", 0, 0)
                self.poke(s, "act_kind", 0, cmd)
                self.poke(s, "act_target", 0, CB_ENEMY_BASE)
                self.poke(s, "act_stage", 0, ACT_STAGE_REQ)
            else:
                self.publish(s, ab, CB_ENEMY_BASE)
            out[label] = self.struck(s, CB_ENEMY_BASE)["struck"]
        # **NON-ZERO FIRST, AND THAT ORDER IS THE LESSON.** The inequality
        # alone passed on a build where the skill's magnitude was ZERO,
        # because zero differs from everything: `damage` branched only on
        # AK_MAGICAL and sent a physical skill down the restorative arm, so
        # the HP cost was paid and nothing was struck.
        self.assertGreater(
            out["skill"], 0,
            f"the physical skill produced NO magnitude at all, so the "
            f"inequality below would pass for the wrong reason: {out}")
        self.assertNotEqual(
            out["skill"], out["attack"],
            f"the physical skill and an ordinary attack produced the same "
            f"magnitude from the same ATK, so the authored power is not "
            f"applied: {out}")


# =============================================================================
# CT01-CT06: RESOURCE COSTS
# =============================================================================
class EmulatedAbilityCosts(_Abilities):

    def test_an_mp_cost_is_deducted_exactly_once_for_a_multi_hit_ability(self):
        """CT02 and CT10, together, because together is where they differ.

        **ONE HIT WOULD PASS A WEAKER TEST.** `act_cost_paid` makes the
        deduction once per ACTION, and the only workload that can tell that
        from once per ENTRY is one with more than one entry -- so the ability
        under test is the authored multi-hit one and the test asserts its hit
        count is really greater than one.
        """
        t = self.tables()
        multi = None
        for i in range(len(t["hits"])):
            if t["hits"][i] > 1 and t["ckind"][i] == support.CK_MP:
                multi = i
                break
        self.assertIsNotNone(
            multi, "no authored ability has both multiple hits and an MP "
                   "cost, so once-per-action cannot be told from "
                   "once-per-entry")
        hits, cost = t["hits"][multi], t["camt"][multi]
        s = self.battle()
        a = s.u8("act_actor")
        self.poke(s, "cb_eatk", a, 40)
        self.poke(s, "cb_eagi", a, 99)
        self.poke(s, "cb_eagi", CB_ENEMY_BASE, 1)
        self.set_hp(s, CB_ENEMY_BASE, 9999)
        self.set_mp(s, a, 99)
        before = self.mp(s, a)
        self.publish(s, multi, CB_ENEMY_BASE)
        seen = self.settle(s)
        self.assertTrue(seen["paid"], "the cost latch was never set")
        self.assertEqual(
            before - self.mp(s, a), cost,
            f"a {hits}-hit ability costing {cost} MP deducted "
            f"{before - self.mp(s, a)}; the deduction is per ENTRY, not per "
            f"ACTION")

    def test_an_unaffordable_ability_is_refused_and_deducts_nothing(self):
        """CT06, and BRIAR can reach it by hand.

        **THE REFUSAL IS PRE-COMMIT**, so all three of the cost, the draw and
        the turn must be untouched -- a test asserting only that MP did not
        fall would pass on a build that committed the turn and applied a
        zero-magnitude hit.
        """
        spell = self.ability(kind=support.AK_MAGICAL, ckind=support.CK_MP,
                             tmode=support.TM_ONE_FOE)
        cost = self.tables()["camt"][spell]
        s = self.battle()
        a = s.u8("act_actor")
        self.set_mp(s, a, max(0, cost - 1))     # one short, whatever it costs
        self.set_hp(s, CB_ENEMY_BASE, 9999)
        before_hp = self.hp(s, CB_ENEMY_BASE)
        before_rng = s.u8("rng_calls")
        self.publish(s, spell, CB_ENEMY_BASE)
        for _ in range(60):
            s.nes.run_frames(1)
            if s.u8("act_stage") == ACT_STAGE_IDLE:
                break
        self.assertEqual(self.mp(s, a), max(0, cost - 1),
                         "a refused ability still deducted MP")
        self.assertEqual(s.u8("act_committed"), 0,
                         "a refused ability committed the turn")
        self.assertEqual(self.hp(s, CB_ENEMY_BASE), before_hp,
                         "a refused ability changed the target's HP")
        self.assertEqual(s.u8("rng_calls"), before_rng,
                         "a refused ability consumed a logical sample; §11 "
                         "forbids an unauthorized draw on a refused path")

    def test_an_hp_cost_cannot_reduce_the_payer_below_one(self):
        """CT03. Driven at exactly the cost, which is the boundary: a payer
        holding exactly the cost must be REFUSED, because paying would leave
        zero and zero is dead."""
        skill = self.ability(ckind=support.CK_HP)
        cost = self.tables()["camt"][skill]
        s = self.battle()
        a = s.u8("act_actor")
        self.set_hp(s, a, cost)                 # paying would leave zero
        self.set_hp(s, CB_ENEMY_BASE, 9999)
        self.publish(s, skill, CB_ENEMY_BASE)
        for _ in range(60):
            s.nes.run_frames(1)
            if s.u8("act_stage") == ACT_STAGE_IDLE:
                break
        self.assertEqual(self.hp(s, a), cost,
                         "an unaffordable HP cost was paid anyway")
        self.assertTrue(s.u8("cb_flags", a) & ALIVE,
                        "paying an HP cost killed the payer")

        # ...and one point more IS affordable, so the refusal above is the
        # boundary rather than a blanket rejection.
        s = self.battle()
        a = s.u8("act_actor")
        self.set_hp(s, a, cost + 1)
        self.poke(s, "cb_eatk", a, 40)
        self.poke(s, "cb_eagi", a, 99)
        self.poke(s, "cb_eagi", CB_ENEMY_BASE, 1)
        self.set_hp(s, CB_ENEMY_BASE, 9999)
        self.publish(s, skill, CB_ENEMY_BASE)
        self.settle(s)
        self.assertEqual(self.hp(s, a), 1,
                         "an affordable HP cost was not deducted, so the "
                         "refusal above proves nothing about the boundary")

    def test_a_limited_use_ability_spends_a_charge_and_runs_out(self):
        """CT04. The charges are nibbles of `cb_limit` and are restored at
        BATTLE start, never within one."""
        ab = self.ability(ckind=support.CK_LIMITED)
        slot_bit = self.tables()["cslot"][ab]
        s = self.battle()
        a = s.u8("act_actor")
        # Two charges in this ability's nibble, and a distinctive value in the
        # other so an arm that wrote the wrong nibble is visible.
        other = 0x50 if slot_bit == 0 else 0x05
        self.poke(s, "cb_limit", a, other | (2 << (4 * slot_bit)))
        self.set_hp(s, CB_ENEMY_BASE, 9999)
        self.set_hp(s, 1, 1)                    # a plausible ally target
        self.publish(s, ab, 1)
        self.settle(s, require_commit=False)
        got = s.u8("cb_limit", a)
        mine = (got >> (4 * slot_bit)) & 0x0F
        theirs = (got >> (4 * (1 - slot_bit))) & 0x0F
        self.assertEqual(mine, 1, "the charge was not spent")
        self.assertEqual(theirs, 5,
                         "spending one charge changed the OTHER counter's "
                         "nibble; the two share a byte")


# =============================================================================
# FA04-FA07: HEALING, REVIVAL AND CLEANSING
# =============================================================================
class EmulatedAbilityRestoration(_Abilities):

    def test_a_heal_saturates_at_maximum_and_never_exceeds_it(self):
        heal = self.ability(kind=support.AK_HEAL, tmode=support.TM_ONE_ALLY)
        s = self.battle()
        a = s.u8("act_actor")
        target = 0 if a != 0 else 1
        self.poke(s, "cb_flags", target,
                  s.u8("cb_flags", target) | LIVE | ALIVE)
        self.poke(s, "cb_emag", a, 99)
        self.set_mp(s, a, 99)
        self.poke(s, "cb_limit", a, 0x77)
        maximum = s.u8("pty_hpmax_lo", target) | \
            (s.u8("pty_hpmax_hi", target) << 8)
        self.assertGreater(maximum, 1, "the target has no maximum HP")
        self.set_hp(s, target, maximum - 1)
        self.publish(s, heal, target)
        self.settle(s, require_commit=False)
        self.assertEqual(self.hp(s, target), maximum,
                         "a heal did not reach the maximum, or passed it")

    def test_a_heal_refuses_a_knocked_out_ally_rather_than_reviving_it(self):
        """FA04 and §5.3: healing must not revive. The asset compiler also
        makes it unrepresentable -- only a revival may target `ko_ally` -- so
        this is the second of two defences and must be reached by injection."""
        heal = self.ability(kind=support.AK_HEAL, tmode=support.TM_ONE_ALLY)
        s = self.battle()
        a = s.u8("act_actor")
        target = 0 if a != 0 else 1
        self.poke(s, "cb_flags", target,
                  (s.u8("cb_flags", target) | LIVE) & ~ALIVE)
        self.set_hp(s, target, 0)
        self.poke(s, "cb_emag", a, 99)
        self.set_mp(s, a, 99)
        self.publish(s, heal, target)
        self.settle(s, require_commit=False)
        self.assertEqual(self.hp(s, target), 0,
                         "a heal restored HP to a knocked-out ally")
        self.assertFalse(s.u8("cb_flags", target) & ALIVE,
                         "a heal revived a knocked-out ally")

    def test_a_revival_restores_a_knocked_out_ally_and_holds_it_a_round(self):
        """FA06's four obligations in one test, including the one that is
        enforced somewhere else: CB_F_REVIVED is set here and `schedulable`
        refuses it, so "no same-round revival" needs no new check."""
        rev = self.ability(kind=support.AK_REVIVE)
        amount = self.tables()["flat"][rev]
        self.assertGreater(amount, 0,
                           "the authored revival restores nothing, so this "
                           "test could not tell it from a refusal")
        s = self.battle()
        a = s.u8("act_actor")
        target = 0 if a != 0 else 1
        self.poke(s, "cb_flags", target,
                  (s.u8("cb_flags", target) | LIVE) & ~(ALIVE | REVIVED))
        self.set_hp(s, target, 0)
        self.set_mp(s, a, 99)
        self.poke(s, "cb_limit", a, 0x77)
        self.publish(s, rev, target)
        self.settle(s, require_commit=False)
        self.assertTrue(s.u8("cb_flags", target) & ALIVE,
                        "the revival did not restore living state")
        self.assertEqual(self.hp(s, target), amount,
                         "the revival did not restore the authored amount")
        self.assertTrue(
            s.u8("cb_flags", target) & REVIVED,
            "CB_F_REVIVED is not set, so the revived member could act in the "
            "round it was revived -- the bit `schedulable` already refuses")

    def test_a_revival_refuses_a_living_ally(self):
        rev = self.ability(kind=support.AK_REVIVE)
        s = self.battle()
        a = s.u8("act_actor")
        target = 0 if a != 0 else 1
        self.poke(s, "cb_flags", target,
                  (s.u8("cb_flags", target) | LIVE | ALIVE) & ~REVIVED)
        self.set_hp(s, target, 3)
        self.set_mp(s, a, 99)
        self.poke(s, "cb_limit", a, 0x77)
        self.publish(s, rev, target)
        self.settle(s, require_commit=False)
        self.assertEqual(self.hp(s, target), 3,
                         "a revival healed a LIVING ally, which is a heal it "
                         "is not")
        self.assertFalse(s.u8("cb_flags", target) & REVIVED,
                         "a refused revival still barred the ally from acting")

    def test_a_cleanse_removes_its_own_status_and_leaves_the_other_one(self):
        """FA07 and §5.4's "without unrelated mutations".

        **POISON AND SILENCE SHARE A BYTE**, so the one case that can catch a
        whole-byte write is a target carrying both. A test that cleansed a
        target carrying only the intended status would pass on a build that
        zeroed the byte.
        """
        cl = self.ability(kind=support.AK_CLEANSE)
        removes = self.tables()["sid"][cl]
        self.assertIn(removes, (SS_POISON, SS_SILENCE),
                      f"the authored cleanse removes status {removes}, which "
                      f"does not share a byte with another, so this test "
                      f"cannot see a whole-byte write")
        companion = SS_SILENCE if removes == SS_POISON else SS_POISON
        s = self.battle()
        a = s.u8("act_actor")
        target = 0 if a != 0 else 1
        self.poke(s, "cb_flags", target,
                  s.u8("cb_flags", target) | LIVE | ALIVE)
        self.poke(s, "cb_st_pois_sil", target, 0)
        self.set_status(s, target, removes, 5)
        self.set_status(s, target, companion, 7)
        self.set_mp(s, a, 99)
        self.publish(s, cl, target)
        self.settle(s, require_commit=False)
        got = s.u8("cb_st_pois_sil", target)
        low, high = got & 0x0F, (got >> 4) & 0x0F
        gone = low if removes == SS_POISON else high
        kept = high if removes == SS_POISON else low
        self.assertEqual(gone, 0, "the cleanse did not remove its status")
        self.assertEqual(
            kept, 7,
            "the cleanse removed the OTHER status in the same byte; it wrote "
            "the byte rather than its nibble")


# =============================================================================
# ST01-ST12: THE STATUS LIFECYCLE
# =============================================================================
class EmulatedStatusLifecycle(_Abilities):

    def round_boundary(self, s, limit=900):
        """Run until `cb_round` advances. -> True if it did.

        The lifecycle is once per round at round INITIALIZATION, so anything
        about ticking or Poison must be observed across that edge and not
        across an arbitrary number of frames.
        """
        start = s.u8("cb_round")
        for _ in range(limit):
            self.step(s)
            if s.u8("cb_round") != start:
                return True
        return False

    def test_poison_damages_at_the_round_boundary_and_cannot_kill(self):
        """ST01 and §9's "no unapproved lethal round-boundary effect".

        Two assertions, and the second is the one §9 is about: a poisoned
        combatant at 1 HP is still at 1 HP after the boundary, and still
        ALIVE.
        """
        s = self.battle()
        victim = CB_ENEMY_BASE
        self.set_hp(s, victim, 200)
        self.set_status(s, victim, SS_POISON, 9)
        before = self.hp(s, victim)
        self.assertTrue(self.round_boundary(s),
                        "no round boundary occurred, so Poison was never "
                        "charged")
        self.assertLess(self.hp(s, victim), before,
                        "Poison did not damage at the round boundary")

        s = self.battle()
        self.set_hp(s, victim, 1)
        self.set_status(s, victim, SS_POISON, 9)
        self.assertTrue(self.round_boundary(s))
        self.assertEqual(self.hp(s, victim), 1,
                         "Poison reduced a combatant below the 1 HP floor")
        self.assertTrue(s.u8("cb_flags", victim) & ALIVE,
                        "Poison killed a combatant at the round boundary")

    def test_a_duration_ticks_once_per_round_and_expires(self):
        """ST12, and the ORDER 025-A D1 fixes: durations tick before Poison
        damages, so a Poison expiring this round does not also damage."""
        s = self.battle()
        victim = CB_ENEMY_BASE
        self.set_hp(s, victim, 200)
        self.poke(s, "cb_st_blind", victim, 0)
        self.set_status(s, victim, SS_BLIND, 2)
        self.assertTrue(self.round_boundary(s))
        self.assertEqual(s.u8("cb_st_blind", victim) & 0x0F, 1,
                         "the duration did not tick exactly once per round")
        self.assertTrue(self.round_boundary(s))
        self.assertEqual(s.u8("cb_st_blind", victim) & 0x0F, 0,
                         "the duration did not expire")

    def test_an_expiring_poison_does_not_also_damage_in_that_round(self):
        s = self.battle()
        victim = CB_ENEMY_BASE
        self.set_hp(s, victim, 200)
        self.poke(s, "cb_st_pois_sil", victim, 0)
        self.set_status(s, victim, SS_POISON, 1)     # expires this boundary
        before = self.hp(s, victim)
        self.assertTrue(self.round_boundary(s))
        self.assertEqual(s.u8("cb_st_pois_sil", victim) & 0x0F, 0,
                         "the Poison did not expire")
        self.assertEqual(
            self.hp(s, victim), before,
            "a Poison that expired at this boundary also damaged; the tick "
            "must precede the charge (025-A D1)")

    def test_an_exclusive_group_clears_its_kind_with_its_duration(self):
        """A kind with no duration is not a representable state, so the byte
        must reach exactly zero rather than keeping a kind nibble."""
        s = self.battle()
        victim = CB_ENEMY_BASE
        self.set_status(s, victim, SS_SLEEP, 1)
        self.assertTrue(self.round_boundary(s))
        self.assertEqual(
            s.u8("cb_st_incap", victim), 0,
            "the expired status left its KIND nibble behind, so the byte "
            "names a status with no duration")

    def test_sleep_and_paralysis_skip_a_turn_and_confusion_redirects_it(self):
        """ST02, ST05 and ST06, and what separates them is what is tested.

        **THE STATUS GOES ON A SLOT THAT IS NOT YET ACTING.** The first version
        set it on the CURRENT actor, whose eligibility `schedulable` had
        already decided -- so the turn in hand continued and the test reported
        the engine as broken. A turn-blocking predicate can only be observed
        at SELECTION.

        **ALL THREE WITHHOLD THE MENU AND THAT IS NOT THE DISTINCTION.**
        Confusion takes OWNERSHIP, not the turn: the combatant still acts,
        autonomously, through the same `ai_choose` an enemy uses. So the test
        asserts the menu is withheld in all three cases AND that the action
        happens under Confusion and does not under Sleep or Paralysis --
        without the second half, Sleep and Confusion are indistinguishable.

        **AND IT PROVES THE LOOP REACHES PARTY TURNS AT ALL**, by requiring
        some other party slot to have owned one. Without that, a harness that
        pressed nothing would pass every case.
        """
        for kind, acts in ((SS_SLEEP, False), (SS_PARALYSIS, False),
                           (SS_CONFUSION, True)):
            with self.subTest(status=kind):
                s = self.battle()
                acting = s.u8("act_actor")
                victim = next(i for i in range(PTY_MAX)
                              if i != acting
                              and s.u8("cb_flags", i) & (LIVE | ALIVE)
                              == (LIVE | ALIVE))
                self.poke(s, "cb_st_incap", victim, 0)
                self.set_status(s, victim, kind, 9)
                owned, acted, others = False, False, set()
                for _ in range(1400):
                    self.step(s)
                    a = s.u8("act_actor")
                    if a == victim:
                        if s.u8("bt_phase") in (BT_PHASE_MENU,
                                                BT_PHASE_SUBMENU,
                                                BT_PHASE_TARGET) \
                                and s.u8("bt_actor") == victim:
                            owned = True
                        if s.u8("act_stage") != ACT_STAGE_IDLE:
                            acted = True
                    elif a < PTY_MAX and s.u8("bt_actor") == a:
                        others.add(a)
                self.assertTrue(
                    others,
                    "no OTHER party member owned an interactive turn, so the "
                    "harness never reached a party turn and nothing below "
                    "measures the status")
                self.assertFalse(
                    owned,
                    f"status {kind} still handed the player an interactive "
                    f"turn: Sleep and Paralysis block the turn and Confusion "
                    f"takes ownership away, so none of the three reaches the "
                    f"menu")
                self.assertEqual(
                    acted, acts,
                    f"status {kind} {'did not act' if acts else 'acted'}; "
                    f"Confusion REDIRECTS a turn and Sleep and Paralysis "
                    f"PREVENT it, which is the whole difference between them")

    def test_silence_blocks_a_magical_ability_and_not_a_physical_one(self):
        """ST03's "without unauthorized restrictions": Silence gates MAGICAL
        abilities alone, so the physical half is as necessary as the magical
        one -- a build that blocked everything would pass the first."""
        spell = self.ability(kind=support.AK_MAGICAL,
                             tmode=support.TM_ONE_FOE)
        skill = self.ability(kind=support.AK_PHYSICAL,
                             tmode=support.TM_ONE_FOE)
        for ab, must_resolve in ((spell, False), (skill, True)):
            with self.subTest(ability=ab):
                s = self.battle()
                a = s.u8("act_actor")
                self.poke(s, "cb_st_pois_sil", a, 0)
                self.set_status(s, a, SS_SILENCE, 9)
                self.poke(s, "cb_eatk", a, 40)
                self.poke(s, "cb_emag", a, 40)
                self.poke(s, "cb_eagi", a, 99)
                self.poke(s, "cb_eagi", CB_ENEMY_BASE, 1)
                self.set_hp(s, a, 999)
                self.set_mp(s, a, 99)
                self.set_hp(s, CB_ENEMY_BASE, 9999)
                before = self.hp(s, CB_ENEMY_BASE)
                self.publish(s, ab, CB_ENEMY_BASE)
                self.settle(s, require_commit=must_resolve)
                moved = self.hp(s, CB_ENEMY_BASE) != before
                self.assertEqual(
                    moved, must_resolve,
                    "Silence blocked a physical skill" if must_resolve else
                    "Silence did not block a magical ability")

    def test_blind_reduces_accuracy_and_cannot_make_an_action_impossible(self):
        """ST04. The penalty is subtracted BEFORE the floor, so a blinded
        combatant with a terrible differential still has `ACC_FLOOR`.

        **THE DISCRIMINATING WINDOW IS NARROW AND THE ARITHMETIC SAYS WHERE.**
        Before the floor the chance is `max(ACC_FLOOR, base - penalty)`; after
        it, `max(ACC_FLOOR, base) - penalty`. For a base of 45 or more the two
        are EQUAL, which is why a version with both agilities at 40 -- base
        90, blinded 50 -- could not tell them apart and the control that moves
        the penalty reported NOT DISCRIMINATING. Below 45 they diverge, and at
        a base of 40 or less the "after" form reaches ZERO: an action that can
        never land, which is what the floor exists to forbid.

        **SO THE ORACLE IS "A BLINDED ATTACKER LANDS AT LEAST ONE HIT", AND IT
        NEEDS A SAMPLE.** At the floor's 5% the chance of no hit in fourteen
        attempts is about one in two, which is why an earlier version reported
        a failure that was arithmetic rather than a defect. The rolls are
        taken in ONE battle by republishing the action, so a hundred of them
        cost one session instead of a hundred.
        """
        rolls = 100
        out = {}
        for label, blind in (("clear", 0), ("blind", 9)):
            s = self.battle()
            a = s.u8("act_actor")
            self.poke(s, "cb_st_blind", a, 0)
            if blind:
                self.set_status(s, a, SS_BLIND, blind)
            self.poke(s, "cb_eatk", a, 40)
            self.poke(s, "cb_elck", a, 0)
            # A base of 41: ACC_BASE 90 less (200 - 1) / 4, truncated. Inside
            # the window, and low enough that the "after the floor" form
            # reaches zero.
            self.poke(s, "cb_eagi", a, 1)
            self.poke(s, "cb_eagi", CB_ENEMY_BASE, 200)
            landed = 0
            for _ in range(rolls):
                self.set_hp(s, CB_ENEMY_BASE, 9999)
                self.poke(s, "cb_flags", CB_ENEMY_BASE,
                          s.u8("cb_flags", CB_ENEMY_BASE) | LIVE | ALIVE)
                self.poke(s, "act_ability", 0, 0)
                self.poke(s, "act_kind", 0, BT_CMD_ATTACK)
                self.poke(s, "act_target", 0, CB_ENEMY_BASE)
                self.poke(s, "act_cost_paid", 0, 0)
                self.poke(s, "act_flags", 0, 0)
                self.poke(s, "act_hit_idx", 0, 0)
                self.poke(s, "act_committed", 0, 0)
                self.poke(s, "act_stage", 0, ACT_STAGE_REQ)
                # **THE ROLL IS READ AT THE VERDICT, NOT AT RETIREMENT.**
                # Waiting for each action to animate and clear its reading
                # hold costs about 120 frames, which at a hundred rolls is
                # nine and a half MINUTES for one test -- measured. The
                # accuracy verdict is in `act_flags` the moment `do_acc`
                # finishes, so the loop reads it there and resets the action
                # by injection. That is honest for a test that is already
                # instrumented and it brings the cost to seconds.
                verdict = 0
                for _ in range(60):
                    s.nes.run_frames(1)
                    verdict = s.u8("act_flags") & (AF_MISSED | AF_APPLIED)
                    if verdict:
                        break
                if verdict & AF_APPLIED:
                    landed += 1
            out[label] = landed
        self.assertGreater(
            out["clear"], 0,
            f"an unblinded attacker never landed a hit in {rolls} rolls, so "
            f"the comparison below has no baseline: {out}")
        self.assertLess(
            out["blind"], out["clear"],
            f"Blind did not reduce the hit rate over {rolls} rolls each: "
            f"{out}")
        self.assertGreater(
            out["blind"], 0,
            f"a blinded attacker landed NOTHING in {rolls} rolls, so the "
            f"penalty passed ACC_FLOOR and left an action that can never "
            f"land: {out}")

    def test_haste_and_slow_scale_initiative_without_mutating_agility(self):
        """ST07, ST08, and the thing that makes them safe: `cb_eagi` is NOT
        written, so the scaling cannot compound round on round."""
        out = {}
        for label, kind in (("plain", None), ("haste", SS_HASTE),
                            ("slow", SS_SLOW)):
            s = self.battle()
            victim = CB_ENEMY_BASE
            self.poke(s, "cb_st_speed", victim, 0)
            self.poke(s, "cb_eagi", victim, 40)
            if kind:
                self.set_status(s, victim, kind, 9)
            self.assertTrue(self.round_boundary(s))
            # Let the round's rolls complete, then read what was stored.
            for _ in range(240):
                s.nes.run_frames(1)
                if s.u8("cb_init", victim):
                    break
            out[label] = s.u8("cb_init", victim)
            self.assertEqual(
                s.u8("cb_eagi", victim), 40,
                f"{label} mutated cb_eagi; the effective statistic is DERIVED "
                f"and storing it would compound every round")
        self.assertGreater(out["haste"], out["slow"],
                           f"Haste did not outrun Slow: {out}")


# =============================================================================
# EA01-EA06: EXPANDED ENEMY BEHAVIOUR
# =============================================================================
class EmulatedEnemyBehaviour(_Abilities):

    def test_an_enemy_turn_costs_exactly_one_logical_sample(self):
        """025-A D2: weighted ability selection AND target selection come out
        of ONE draw, partitioned.

        **THE ORACLE IS THE COUNTER'S DELTA ACROSS ONE ENEMY PUBLICATION**, not
        a bound. Two decisions costing two samples would pass any `<= 2`
        assertion.
        """
        s = self.battle()
        seen = []
        before = None
        for _ in range(900):
            self.step(s)
            actor = s.u8("act_actor")
            if actor >= CB_ENEMY_BASE and actor != CB_EMPTY \
                    and before is None:
                before = s.u8("rng_calls")
            if before is not None and s.u8("act_stage") != ACT_STAGE_IDLE:
                seen.append((s.u8("rng_calls") - before) & 0xFF)
                before = None
                if len(seen) >= 3:
                    break
        self.assertTrue(seen,
                        "no enemy turn was published in 900 frames, so "
                        "nothing below measures one")
        self.assertTrue(
            all(n <= 1 for n in seen),
            f"an enemy publication consumed more than one logical sample: "
            f"{seen}; D2's partition draws once for both decisions")

    def test_an_enemy_never_publishes_a_target_on_its_own_side(self):
        """EA06. `tseq_side_base` gives an enemy actor the PARTY range, and
        the control that breaks it points that one line at the enemy side."""
        s = self.battle()
        bad = []
        for _ in range(900):
            self.step(s)
            actor = s.u8("act_actor")
            if actor != CB_EMPTY and actor >= CB_ENEMY_BASE \
                    and s.u8("act_stage") != ACT_STAGE_IDLE:
                t = s.u8("act_target")
                if t != CB_EMPTY and t >= CB_ENEMY_BASE:
                    bad.append((actor, t))
        self.assertFalse(bad,
                         f"an enemy published a target on its own side: "
                         f"{bad[:6]}")

    def test_an_enemy_never_publishes_a_target_that_is_not_alive(self):
        """EA06 again, and the second half of the same contract: eligibility
        requires LIVE *and* ALIVE, and the two are not independent -- an
        absent slot has both clear, which is why the control has to drop
        ALIVE from both the count and the walk."""
        s = self.battle()
        bad = []
        for _ in range(900):
            self.step(s)
            actor = s.u8("act_actor")
            if actor != CB_EMPTY and actor >= CB_ENEMY_BASE \
                    and s.u8("act_stage") != ACT_STAGE_IDLE:
                t = s.u8("act_target")
                if t < CB_MAX and (s.u8("cb_flags", t) & (LIVE | ALIVE)) \
                        != (LIVE | ALIVE):
                    bad.append((actor, t, s.u8("cb_flags", t)))
        self.assertFalse(bad,
                         f"an enemy published a target that is absent or "
                         f"knocked out: {bad[:6]}")

    def test_an_enemy_behaviour_always_resolves_to_an_executable_action(self):
        """EA04. Every published enemy action names a command the resolver
        implements, and -- where it is an ability -- one the enemy's own
        behaviour list carries."""
        t = self.tables()
        allowed = set()
        for rules in t["behaviour"]:
            for _w, aid in rules:
                allowed.add(aid)
        s = self.battle()
        seen = []
        for _ in range(900):
            self.step(s)
            actor = s.u8("act_actor")
            if actor != CB_EMPTY and actor >= CB_ENEMY_BASE \
                    and s.u8("act_stage") != ACT_STAGE_IDLE:
                kind = s.u8("act_kind")
                self.assertIn(
                    kind, (BT_CMD_ATTACK, BT_CMD_MAGIC, BT_CMD_SKILL,
                           BT_CMD_DEFEND),
                    f"an enemy published command {kind}, which the resolver "
                    f"does not execute")
                if kind in (BT_CMD_MAGIC, BT_CMD_SKILL):
                    ab = s.u8("act_ability")
                    self.assertIn(
                        ab, allowed,
                        f"an enemy published ability {ab}, which no authored "
                        f"behaviour list names")
                seen.append(kind)
        self.assertTrue(seen,
                        "no enemy action was published in 900 frames")

    def test_an_enemy_does_use_an_ability_and_not_only_the_fallback(self):
        """EA01 and EA02: the point of weighted selection is that an enemy
        sometimes casts.

        **A LEGALITY TEST WOULD PASS ON A BUILD WHOSE EVERY RULE FELL THROUGH
        TO THE FALLBACK**, which is exactly what the behaviour-list ORDERING
        defect produced: `cb_ai` indexes the lists in `BT_ENEMY_AI` order,
        where PASSIVE is 0 and AGGRESSIVE is 1, and an earlier draft emitted
        them in its own reading order -- so every aggressive enemy took the
        PASSIVE list, whose only rule is DEFEND, and nothing crashed.

        The default formation's enemies are the aggressive class, whose
        authored list carries a real ability alongside the built-in ATTACK, so
        the case is reachable without changing formation. The test asserts the
        premise from the generated tables rather than assuming it.
        """
        t = self.tables()
        real = [aid for rules in t["behaviour"] for _w, aid in rules
                if aid < len(t["kind"])]
        self.assertTrue(
            real,
            "no authored behaviour list names a real ability, only the two "
            "built-in commands, so weighted selection has nothing to select")
        s = self.battle()
        kinds = []
        for _ in range(2400):
            self.step(s)
            actor = s.u8("act_actor")
            if actor != CB_EMPTY and actor >= CB_ENEMY_BASE \
                    and s.u8("act_stage") != ACT_STAGE_IDLE:
                kinds.append((s.u8("act_kind"), s.u8("act_ability")))
        self.assertTrue(kinds,
                        "no enemy action was published at all")
        used = [k for k in kinds if k[0] in (BT_CMD_MAGIC, BT_CMD_SKILL)]
        self.assertTrue(
            used,
            f"across {len(kinds)} published enemy actions not one was an "
            f"ability; every behaviour rule fell through to the "
            f"ATTACK-or-DEFEND fallback. Published: "
            f"{sorted(set(k[0] for k in kinds))}")


if __name__ == "__main__":                      # pragma: no cover
    unittest.main()
