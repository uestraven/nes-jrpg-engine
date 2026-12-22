"""025-E-R1: M2-F.5 integrated into the Celestina game, on the GAME ROM.

    cd game/celestina-demo/tests && python3 -m unittest test_game_celestina_abilities

GAME-OWNED AND DELIBERATELY OUTSIDE THE ENGINE'S GATE INVENTORY, for the
reason `test_game_celestina.py` records: `gate_runner.py` reconciles that
inventory as set algebra in which an unexpected identifier is fatal.

**WHAT THIS ADDS OVER THE ENGINE'S OWN ABILITY SUITE, AND WHAT IT DOES NOT.**
`tests/test_emulated_abilities.py` qualifies the MECHANICS on the engine ROM --
costs, magnitudes, saturation, the status lifecycle, the weighted enemy
choice -- and 1,533 gate tests stand behind them. Re-running that here would be
the "repeated qualification of unaffected functionality" §5 of the directive
tells us to avoid: the engine code in the two ROMs is byte-for-byte the same
module set, and the game suites already assert that.

What is NOT established by any of it is that the GAME'S OWN CONTENT reached the
ROM and works: that CELESTINA is in the party with HER ability list, that the
abilities the game authored are the ones compiled in, that casting one in the
game spends the game's MP and strikes the game's enemy, and that the caster the
encounter depends on survives long enough to be seen casting.

Those are this module's claims, and every one of them is about content.
"""
import json
import os
import pathlib
import sys
import unittest

GAME = pathlib.Path(__file__).resolve().parents[1]
REPO = GAME.parents[1]
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "tools"))

import support                                           # noqa: E402

BUILD = REPO / "build"
GAME_NAME = os.environ.get("CELESTINA_ROM_NAME", "celestina-jrpg")
GAME_ROM = BUILD / f"{GAME_NAME}.nes"
GAME_MAP = BUILD / f"{GAME_NAME}.map"
GAME_DBG = BUILD / f"{GAME_NAME}.dbg"
RESOURCES = GAME / "resources-ch002c"

LIVE, ALIVE = 0x01, 0x04
CB_ENEMY_BASE, CB_EMPTY = 4, 0xFF
ACT_STAGE_REQ = 1
BT_CMD_ATTACK, BT_CMD_MAGIC, BT_CMD_SKILL, BT_CMD_DEFEND = 0, 1, 2, 3
BT_PHASE_MENU, BT_PHASE_SUBMENU = 2, 3
AB_EMPTY = 0xFF


def require_build():
    missing = [str(p) for p in (GAME_ROM, GAME_MAP, GAME_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest(
            "run game/celestina-demo/build-game.sh first; missing: "
            + ", ".join(missing))


class GameSession(support.BattleSession):
    """The Celestina production ROM, booted by the engine's own session.

    `ARTIFACTS` and `REQUIRE` are overridden rather than the constructor, so
    there is ONE boot sequence and ONE definition of readiness -- the
    arrangement `support.AxisSession` established and every fixture session
    since has followed.
    """
    ARTIFACTS = staticmethod(lambda: (GAME_ROM, GAME_MAP, GAME_DBG))
    REQUIRE = staticmethod(lambda: require_build())


def authored():
    return json.loads((RESOURCES / "battle" / "battle.json").read_text())


def roster():
    return json.loads((RESOURCES / "characters" / "roster.json").read_text())


# =============================================================================
# The authored content reached the ROM
# =============================================================================
class GameHostAbilityContent(unittest.TestCase):
    """HOST-side: what the asset compiler emitted for the GAME's resource root.

    The generated directory is the game build's own (`build/generated-
    celestina`), not the engine's -- comparing against the engine's would be
    comparing the game's ROM to the engine's content, which is the mistake the
    four-override build convention exists to prevent.
    """

    GEN = BUILD / "generated-game" / "world_battle_data.inc"
    CONST = BUILD / "generated-game" / "world_battle.inc"

    @classmethod
    def setUpClass(cls):
        if not cls.GEN.exists():
            raise unittest.SkipTest(
                "run game/celestina-demo/build-game.sh first; "
                f"{cls.GEN} is missing")
        cls.text = cls.GEN.read_text()
        cls.consts = cls.CONST.read_text()

    def table(self, label):
        return support._gen_bytes(self.text, label)

    def test_every_authored_ability_is_in_the_game_rom(self):
        want = [a["name"] for a in authored()["abilities"]]
        self.assertTrue(want, "the game authors no abilities at all")
        raw = self.table("bt_abil_kind")
        self.assertEqual(
            len(raw), len(want),
            f"the game authors {len(want)} abilities and the ROM carries "
            f"{len(raw)}")
        # **THE LABEL TABLE IS QUOTED STRINGS, NOT NUMERIC BYTES**, so
        # `support._gen_bytes` cannot read it: it parses a `.byte` operand as
        # an integer and raises on `"FLAME "`. The rows are read as text here,
        # which is what they are.
        import re as _re
        m = _re.search(r"^bt_abil_name:$", self.text, _re.M)
        self.assertIsNotNone(m, "the ROM has no bt_abil_name table")
        labels = []
        for line in self.text[m.end():].splitlines()[1:]:
            q = _re.match(r'\s*\.byte\s+"([^"]*)"', line)
            if not q:
                break
            labels.append(q.group(1).rstrip())
        self.assertEqual(
            labels, want,
            f"the ROM's label table reads {labels} and the game authors "
            f"{want}")

    def test_celestina_carries_her_own_ability_list(self):
        """**BY CHARACTER, NOT BY SLOT, AND THAT IS THE POINT.**
        `bt_char_abil` is in ROSTER order and the runtime resolves it through
        `pty_id`; a list indexed by slot would hand a member someone else's
        spells the moment a party of two occupied slots 0 and 3.
        """
        names = [c["name"] for c in roster()["characters"]]
        self.assertIn("CELESTINA", names,
                      f"CELESTINA is not in the game roster: {names}")
        per = int(support._gen_const(self.consts, "AB_PER_CHARACTER"))
        flat = self.table("bt_char_abil")
        rows = [flat[i:i + per] for i in range(0, len(flat), per)]
        abil = [a["name"] for a in authored()["abilities"]]
        pa = authored()["party_abilities"]
        for i, who in enumerate(names):
            with self.subTest(character=who):
                got = [abil[a] for a in rows[i] if a != AB_EMPTY]
                self.assertEqual(
                    got, pa.get(who, []),
                    f"{who}'s compiled list is {got} and the game authors "
                    f"{pa.get(who, [])}")

    def test_the_game_keeps_an_unaffordable_ability_reachable(self):
        """BRIAR is given BLAZE deliberately: 9 MP against a maximum of 4.

        **THE REFUSAL IS A MECHANIC THE EXECUTIVE IS MEANT TO SEE**, not one a
        test injects. If a balance change ever makes it affordable, this says
        so rather than letting the demonstration quietly lose a case.
        """
        pa = authored()["party_abilities"]
        by_name = {a["name"]: a for a in authored()["abilities"]}
        chars = {c["name"]: c for c in roster()["characters"]}
        found = []
        for who, lst in pa.items():
            for n in lst:
                a = by_name[n]
                if a.get("cost") == "mp" and \
                        a.get("amount", 0) > chars[who]["mp_max"]:
                    found.append((who, n, a["amount"], chars[who]["mp_max"]))
        self.assertTrue(
            found,
            f"no party member carries an ability they can never afford, so "
            f"the cost-refusal case is not reachable in ordinary play: "
            f"{ {w: l for w, l in pa.items()} }")

    def test_the_caster_the_encounter_needs_can_survive_to_act(self):
        """025-E-R1 §3.5's practical encounter rests on the CRAWLER casting.

        Turn order is by agility, so three party members act before it does.
        At its original 46 HP it was measured dead before its first turn --
        the two GRUBs beside it published 101 actions each and the caster
        published NONE. This asserts the arithmetic that makes it observable,
        rather than the figure, so a stat change that breaks the premise fails
        here and names the reason.
        """
        enemies = {e["name"]: e["combat"] for e in authored()["enemies"]}
        casters = [n for n, c in enemies.items() if c.get("ai") == "caster"]
        self.assertTrue(casters, "no enemy is authored as a caster")
        chars = {c["name"]: c for c in roster()["characters"]}
        for n in casters:
            c = enemies[n]
            faster = [w for w, ch in chars.items()
                      if ch["agility"] > c["agility"]]
            # The worst case is every faster member landing an ordinary
            # attack, each reduced by half the caster's defence.
            worst = sum(max(1, chars[w]["attack"] - c["defense"] // 2)
                        for w in faster)
            with self.subTest(enemy=n):
                self.assertGreater(
                    c["hp"], worst,
                    f"{n} has {c['hp']} HP and the {len(faster)} party "
                    f"members faster than it ({faster}) can deal {worst} "
                    f"before its first turn, so the only caster in the game "
                    f"may never act and §3.5's encounter cannot demonstrate "
                    f"an enemy ability")


# =============================================================================
# The content works, in the game
# =============================================================================
class GameEmulatedAbilityIntegration(unittest.TestCase):
    """EMULATED, on the Celestina ROM. One cast, end to end."""

    def poke(self, s, name, off, val):
        s.nes.ram[(s.addr(name) + off) & 0x07FF] = val

    def hp(self, s, i):
        return s.u8("cb_hp_lo", i) | (s.u8("cb_hp_hi", i) << 8)

    def mp(self, s, i):
        return s.u8("cb_mp_lo", i) | (s.u8("cb_mp_hi", i) << 8)

    def test_the_game_party_is_celestinas_and_has_battle_local_mp(self):
        s = GameSession()
        s.enter_battle()
        s.wait_for_a_turn()
        names = [c["name"] for c in roster()["characters"]]
        start = roster()["starting_party"]
        self.assertEqual(start[0], "CELESTINA",
                         f"the game's starting party leads with {start[0]}")
        # The battle-local pool is seeded from the persistent one at entry.
        for slot, who in enumerate(start):
            with self.subTest(slot=slot, character=who):
                want = [c for c in roster()["characters"]
                        if c["name"] == who][0]["mp_max"]
                self.assertEqual(
                    self.mp(s, slot), want,
                    f"{who} in slot {slot} entered the battle with "
                    f"{self.mp(s, slot)} MP and the roster says {want}")
        del names

    def test_a_cast_in_the_game_spends_the_games_mp_and_strikes(self):
        """**THE ONE END-TO-END CLAIM, AND IT IS ABOUT THE GAME'S NUMBERS.**
        The engine suite proves the pipeline; this proves the game's authored
        ability, cost and enemy are what the pipeline ran on.
        """
        t = {a["name"]: a for a in authored()["abilities"]}
        spell = next(n for n, a in t.items()
                     if a["kind"] == "magical" and a["target"] == "one_foe"
                     and a.get("cost") == "mp")
        index = [a["name"] for a in authored()["abilities"]].index(spell)
        cost = t[spell]["amount"]

        s = GameSession()
        s.enter_battle()
        s.wait_for_a_turn()
        actor = s.u8("act_actor")
        self.assertLess(actor, 4, "no party member owns the turn")
        self.poke(s, "cb_emag", actor, 60)
        self.poke(s, "cb_eagi", actor, 99)
        self.poke(s, "cb_eagi", CB_ENEMY_BASE, 1)
        self.poke(s, "cb_mp_lo", actor, 99)
        self.poke(s, "cb_mp_hi", actor, 0)
        self.poke(s, "cb_hp_lo", CB_ENEMY_BASE, 0x0F)
        self.poke(s, "cb_hp_hi", CB_ENEMY_BASE, 0x27)      # 9999
        before_mp = self.mp(s, actor)
        before_hp = self.hp(s, CB_ENEMY_BASE)

        self.poke(s, "act_ability", 0, index)
        self.poke(s, "act_kind", 0, BT_CMD_MAGIC)
        self.poke(s, "act_target", 0, CB_ENEMY_BASE)
        self.poke(s, "act_stage", 0, ACT_STAGE_REQ)
        committed = False
        for _ in range(260):
            s.nes.run_frames(1)
            if s.u8("act_committed"):
                committed = True
            if committed and s.u8("act_stage") == 0 \
                    and s.u8("act_committed") == 0:
                break
        self.assertTrue(committed, f"{spell} never committed in the game ROM")
        self.assertEqual(
            before_mp - self.mp(s, actor), cost,
            f"{spell} costs {cost} MP in the game's resources and the ROM "
            f"deducted {before_mp - self.mp(s, actor)}")
        self.assertLess(
            self.hp(s, CB_ENEMY_BASE), before_hp,
            f"{spell} struck the game's enemy for nothing")

    def test_an_enemy_in_the_game_uses_an_authored_ability(self):
        """§3.5: the encounter must DEMONSTRATE expanded enemy behaviour.

        The default formation's enemies are the aggressive class, whose
        authored list carries a real ability beside the built-in ATTACK. A
        legality check would pass on a build whose every rule fell through to
        the fallback, which is what the behaviour-ordering defect produced --
        so this requires an ability to be USED.
        """
        s = GameSession()
        s.enter_battle()
        s.wait_for_a_turn()
        kinds = []
        for _ in range(2400):
            support.confirm_owned_turn(s)
            s.nes.run_frames(1)
            a = s.u8("act_actor")
            if a != CB_EMPTY and a >= CB_ENEMY_BASE and s.u8("act_stage"):
                kinds.append(s.u8("act_kind"))
        self.assertTrue(kinds, "no enemy acted in the game ROM at all")
        self.assertTrue(
            [k for k in kinds if k in (BT_CMD_MAGIC, BT_CMD_SKILL)],
            f"across {len(kinds)} published enemy actions not one was an "
            f"ability; every behaviour rule fell through to the "
            f"ATTACK-or-DEFEND fallback. Published: {sorted(set(kinds))}")

    def test_the_game_submenu_offers_the_acting_characters_abilities(self):
        """AUTHENTIC-ish: the list is opened by ordinary presses and the
        published index must be one the acting character actually carries."""
        s = GameSession()
        s.enter_battle()
        s.wait_for_a_turn()
        actor = s.u8("act_actor")
        self.assertLess(actor, 4, "no party member owns the turn")
        char_id = s.u8("pty_id", actor)
        # 026-G-R1: reached by IDENTITY, not by press count -- the column is
        # compacted, so one DOWN is MAGIC only for a character that has it.
        self.assertTrue(support.battle_open_category(s, 0),
                        "the acting character is not offered MAGIC")
        self.assertEqual(s.u8("bt_phase"), BT_PHASE_SUBMENU,
                         "MAGIC did not open the game's ability list")
        s.chord(support.BUTTON_A)
        published = s.u8("act_ability")
        names = [c["name"] for c in roster()["characters"]]
        abil = [a["name"] for a in authored()["abilities"]]
        mine = authored()["party_abilities"][names[char_id]]
        self.assertIn(
            abil[published], mine,
            f"{names[char_id]} selected {abil[published]}, which is not in "
            f"their authored list {mine}")


if __name__ == "__main__":                      # pragma: no cover
    unittest.main()


# ======================================================================
# 026-F-R2 -- RESONANCE IN THE ACTUAL GAME
# ======================================================================
def resonance():
    import gen_world_assets as gw
    return gw.parse_resonance(RESOURCES / "battle" / "resonance.marks")


class GameHostBattleOutcomes(unittest.TestCase):
    """027: the authored outcome content in the SHIPPED game.

    The engine's tables are the wrong answer here -- the game tree authors its
    own roster, and EN001-B replaced the placeholder GRUB with the Thorn Hare.
    """

    GEN = BUILD / "generated-game"

    def test_every_celestina_enemy_authors_an_experience_reward(self):
        xp = support.enemy_experience(self.GEN)
        b = json.loads((RESOURCES / "battle" / "battle.json").read_text())
        self.assertEqual(
            len(xp), len(b["enemies"]),
            "the reward table and the authored enemies disagree in length")
        for i, e in enumerate(b["enemies"]):
            with self.subTest(enemy=e["name"]):
                self.assertEqual(xp[i], e["combat"]["experience"])
                self.assertGreater(xp[i], 0)

    def test_no_shipped_formation_forbids_escape(self):
        """**A CONTENT STATEMENT, NOT A CAPABILITY ONE.** 027-B requires the
        restriction be SUPPORTED; whether any encounter uses it is authored
        content, and none does. `HostBattleOutcomes` drives the refusal at the
        compiler, which is where CV04's precedent put an unreachable case."""
        self.assertEqual(
            set(support.formation_noflee(self.GEN)), {0},
            "a Celestina formation forbids escape; the playtest instructions "
            "must say which, because a refused FLEE costs a turn")


class GameEmulatedBattleOutcomes(unittest.TestCase):
    """027-F: a complete battle lifecycle in the PRODUCTION GAME ROM."""

    def setUp(self):
        self.s = GameSession()
        self.s.nes.run_frames(40)
        self.s.enter_battle()

    def test_the_game_battle_concludes_announces_and_returns(self):
        s = self.s
        seen = support.battle_drive_to_victory(s)
        self.assertEqual(
            s.u8("cb_outcome"), support.CB_OUT["VICTORY"],
            f"the Celestina battle did not conclude: {sorted(seen)}")
        self.assertTrue(
            [l for l in seen if l.startswith("VICTORY")],
            f"VICTORY was never rendered: {sorted(seen)}")
        reward = s.u8("cb_reward_lo") + 256 * s.u8("cb_reward_hi")
        form = s.u8("bt_sel") >> 4
        xp = support.enemy_experience(BUILD / "generated-game")
        roster = support.formation_roster(form)
        want = sum(xp[d] for d in roster if d != support.CB_EMPTY)
        self.assertEqual(
            reward, want,
            f"formation {form} is worth {want} and the game published "
            f"{reward}")
        # **A VICTORY NO LONGER RETURNS BY ITSELF, AND THAT IS F7-PRES-004.**
        # This waited 600 frames for the scene to release and then reported
        # that it never did -- which was true, and is now the authorised
        # behaviour: the results stay up until the player acknowledges them.
        # The premise is inverted rather than relaxed, so the test asserts
        # BOTH halves -- it must not leave on its own, and it must leave when
        # A is pressed.
        for _ in range(240):
            s.nes.run_frames(1)
        self.assertNotEqual(
            s.u8("bt_phase"), 0,
            "the Celestina battle returned to exploration without the "
            "player acknowledging the results")
        s.chord(support.BUTTON_A)
        for _ in range(600):
            s.nes.run_frames(1)
            if s.u8("bt_phase") == 0:
                break
        self.assertEqual(s.u8("bt_phase"), 0,
                         "the Celestina battle never released the scene "
                         "after the results were acknowledged")


class GameHostCommandVisibility(unittest.TestCase):
    """026-G-R1 in the SHIPPED CONTENT: which Celestina characters are offered
    which commands, and the fact that the feature is reachable by playing.

    The engine demonstration and the game author different rosters, so the
    engine's tables are the wrong answer here -- this reads the GAME build's
    own. `HostCommandVisibility` qualifies the derivation; what this adds is
    that the shipped party actually exercises it.
    """

    GEN = BUILD / "generated-game"

    def blocks(self):
        return support.command_tables(self.GEN)

    def test_the_shipped_party_reaches_the_omission_at_all(self):
        """**OTHERWISE THE FEATURE IS UNREACHABLE AND THE PLAYTEST PROVES
        NOTHING.** If every Celestina character carried both categories the
        column would always show six commands and the Executive would see no
        difference -- which is a CONTENT finding, and this says so rather than
        letting the build look qualified."""
        cmds = self.blocks()[0]
        short = [i for i, b in enumerate(cmds)
                 if b[support.BT_CMD_COUNT] < support.BT_CMD_COUNT]
        self.assertTrue(
            short,
            "no Celestina character is missing a category, so the compacted "
            "command column cannot be observed in the shipped game")
        for ci in short:
            with self.subTest(character=ci):
                self.assertEqual(cmds[ci][0], support.BT_CMD["ATTACK"])

    def test_every_characters_commands_match_its_authored_abilities(self):
        """The column is derived from the GAME's own ability lists, so a
        substitution like WREN's FLURRY-for-BLAZE moves it -- WREN gained a
        physical ability and therefore gained SKILL."""
        b = json.loads((RESOURCES / "battle" / "battle.json").read_text())
        abil = {a["name"]: a for a in b["abilities"]}
        names = [c["name"] for c in roster()["characters"]]
        cmds = self.blocks()[0]
        for ci, name in enumerate(names):
            mine = b["party_abilities"].get(name, [])
            has_skill = any(abil[a]["kind"] == "physical" for a in mine)
            has_magic = any(abil[a]["kind"] != "physical" for a in mine)
            shown = support.character_commands(ci, gen=self.GEN)
            with self.subTest(character=name):
                self.assertEqual(support.BT_CMD["SKILL"] in shown, has_skill,
                                 f"{name} carries {mine}")
                self.assertEqual(support.BT_CMD["MAGIC"] in shown, has_magic,
                                 f"{name} carries {mine}")


class GameHostResonanceAccessibility(unittest.TestCase):
    """**THE STANDING CONTENT REQUIREMENT, AS A TEST.**

    Headquarters: *every mark-bearing ability included in playable
    qualification content must have an accessible compatible follow-up.* An
    introductory demonstration must never present an apparently unusable
    mechanic -- which is precisely what SABLE's FROST was before 026-F-R2: it
    applied an ice mark that NOTHING in the game could consume, because FLURRY
    was the only breaker and no character carried it. A player who cast FROST
    saw a sigil the game could not resolve, which reads as the mechanic being
    broken.

    This is about the GAME. The generic engine demonstration is an internal
    regression resource, not playable qualification content, and it satisfies
    the requirement anyway through ROWAN's FLURRY.
    """

    def setUp(self):
        self.b = authored()
        self.r = resonance()
        self.by = {a["name"]: a for a in self.b["abilities"]}
        self.pa = self.b["party_abilities"]
        self.chars = {c["name"]: c for c in roster()["characters"]}

    def carriers(self, ability):
        return {who for who, lst in self.pa.items() if ability in lst}

    def affordable(self, who, ability):
        """**LISTED IS NOT REACHABLE.** BRIAR carries BLAZE at 9 MP against a
        maximum of 4 and can never cast it -- deliberately, as a refusal the
        Executive is meant to see. A follow-up that cannot be paid for is not
        an accessible follow-up."""
        a = self.by[ability]
        if a.get("cost") == "mp":
            return a.get("amount", 0) <= self.chars[who]["mp_max"]
        if a.get("cost") == "hp":
            return a.get("amount", 0) < self.chars[who]["hp_max"]
        return True

    def test_every_party_mark_has_an_accessible_party_follow_up(self):
        gaps = []
        for applier, _base in sorted(self.r["apply"].items()):
            appliers = {w for w in self.carriers(applier)
                        if self.affordable(w, applier)}
            if not appliers:
                continue                 # no party member can apply it at all
            el = self.by[applier].get("element", "none")
            ok = False
            for breaker, (wants, _bonus) in sorted(self.r["react"].items()):
                if wants != el:
                    continue
                breakers = {w for w in self.carriers(breaker)
                            if self.affordable(w, breaker)}
                # R06: the follow-up must come from a DIFFERENT combatant, so
                # a breaker carried only by the applier's own character is not
                # an accessible follow-up either.
                if breakers - appliers or appliers - breakers:
                    ok = True
                    break
            if not ok:
                gaps.append((applier, el))
        self.assertEqual(
            gaps, [],
            f"{gaps} apply a mark the party cannot consume -- an apparently "
            f"unusable mechanic in playable demonstration content. Either "
            f"give a DIFFERENT character an accessible follow-up for that "
            f"element, or stop the ability applying a mark")

    def test_wren_carries_flurry_and_fire_access_is_preserved(self):
        """026-F-R2's substitution, pinned. It is PROVISIONAL demonstration
        content, so this test says what was approved rather than asserting a
        balance decision: WREN trades BLAZE for FLURRY, and group magic
        survives because SABLE and BRIAR keep BLAZE."""
        self.assertIn("FLURRY", self.pa["WREN"],
                      "WREN no longer carries FLURRY, so the ice combination "
                      "has no accessible follow-up")
        self.assertNotIn("BLAZE", self.pa["WREN"],
                         "WREN carries BLAZE again; the substitution was a "
                         "replacement, not an addition, and the lists are "
                         "four slots")
        self.assertIn("FLAME", self.pa["WREN"],
                      "WREN lost FLAME as well; fire access was to be "
                      "preserved")
        blaze = self.carriers("BLAZE")
        self.assertTrue(
            {"SABLE", "BRIAR"} <= blaze,
            f"BLAZE is carried by {sorted(blaze)}; group magic was to remain "
            f"demonstrable through SABLE and BRIAR")

    def test_the_engine_demonstration_roster_is_untouched(self):
        """**ONLY THE GAME'S PROVISIONAL ASSIGNMENT WAS AUTHORIZED.** The
        generic engine demonstration and its regression fixtures are
        preserved, which is an explicit engineering requirement -- and the
        fixture trees symlink the engine's battle set, so a change there would
        have reached every one of them."""
        e = json.loads((REPO / "assets" / "world" / "battle"
                        / "battle.json").read_text())
        self.assertEqual(
            e["party_abilities"]["WREN"], ["FLAME", "BLAZE", "RALLY", "WAKEN"],
            "the ENGINE tree's WREN was modified; 026-F-R2 authorises a change "
            "to the Celestina game's provisional assignment only")


class GameEmulatedResonanceCombinations(unittest.TestCase):
    """**BOTH PARTY COMBINATIONS, DRIVEN ENTIRELY THROUGH THE CONTROLLER.**

    026-F-R2's engineering requirement is authentic verification, not an
    injected mark: every press below is one a player makes, the application is
    rolled by the engine at its authored probability, and the follow-up is cast
    by a different character on a later turn because that is how the scheduler
    orders them.

    **THE ENCOUNTER IS THE WARDEN AND THAT IS NOT INCIDENTAL.** A thorn hare
    has 18 HP against FLAME's ~56, so the creature that would carry the mark
    dies to the spell applying it; the Warden's 120 survives. The formation is
    reached with the real in-battle gesture -- `B` HELD plus `SELECT` -- rather
    than by writing `bt_sel`.

    Turns the test does not need are passed with DEFEND, which retires a turn
    and deals no damage. ATTACK would whittle the Warden down over the dozens
    of turns the probabilities require.
    """

    FORMATION = 2                       # THE WARDEN
    #: **GENEROUS, AND THE PROBABILITIES SAY WHY.** An application lands at
    #: about 54%, the follow-up has to be a DIFFERENT character owning a later
    #: turn, and that follow-up can itself MISS -- which consumes nothing and
    #: leaves the mark standing for another attempt. FROST is carried by SABLE
    #: alone, so the ice line gets roughly one application chance per round.
    TURN_BUDGET = 120

    @classmethod
    def setUpClass(cls):
        require_build()

    def setUp(self):
        self.s = GameSession()
        self.r = resonance()
        self.b = authored()
        self.by = {a["name"]: a for a in self.b["abilities"]}
        self.ids = [a["name"] for a in self.b["abilities"]]
        self.elements = self.b["elements"]
        self.names = [c["name"] for c in roster()["characters"]]
        self.s.enter_battle()
        self.reach_formation()

    def reach_formation(self):
        """`B` held + `SELECT`, from the command menu, until the formation is
        the one wanted. **Pressed on ONE frame**: the adapter reads SELECT as
        an EDGE and B as the HELD state, which is why both go down together --
        the same reasoning `H.selectMap()` uses for the map gesture."""
        s = self.s
        for _ in range(8):
            if s.u8("bt_sel") >> 4 == self.FORMATION:
                return
            s.chord(support.BUTTON_B | support.BUTTON_SELECT)
            for _ in range(240):
                s.nes.run_frames(1)
                if s.u8("bt_flags") & support.BT_F_REDRAW == 0 \
                        and s.u8("ppu_mask") != 0:
                    break
            s.nes.run_frames(8)
        self.assertEqual(s.u8("bt_sel") >> 4, self.FORMATION,
                         "the formation gesture never reached "
                         f"formation {self.FORMATION}")

    # ------------------------------------------------------------ helpers
    def owner(self):
        return self.s.u8("act_actor")

    def rows_of(self, slot):
        """-> the acting character's authored ability names.

        **NO LONGER A ROW ORDER.** F6-UI-001 split MAGIC and SKILL into
        separate compacted lists, so a name's position in the authored list is
        not the number of DOWN presses that reaches it. Membership is what
        this answers; `position_of` answers where.
        """
        cid = self.s.u8("pty_id", slot)
        lst = self.b["party_abilities"].get(self.names[cid], [])
        return list(lst)

    def position_of(self, slot, name):
        """-> `(category, row)` the live menu reaches `name` at, from the
        GAME build's own generated split -- not the engine's, because the two
        trees authored different lists for WREN."""
        return support.ability_menu_position(
            self.ids.index(name), self.s.u8("pty_id", slot),
            gen=BUILD / "generated-game")

    def pass_turn(self):
        """DEFEND: retires the turn, damages nothing."""
        s = self.s
        if s.u8("bt_phase") == BT_PHASE_SUBMENU:
            s.chord(support.BUTTON_B)
        for _ in range(8):
            if s.u8("bt_cmd") == BT_CMD_DEFEND:
                break
            s.chord(support.BUTTON_DOWN)
        s.chord(support.BUTTON_A)
        s.nes.run_frames(90)

    def restart_battle(self):
        """Leave and re-enter, authentically, to refresh the party's MP.

        **THE EXIT GESTURE IS READ IN THE COMMAND MENU.** `leave_battle`
        chords START and waits; called from a submenu it raised "the battle
        never exited", because a refused cast can leave the ability list open.
        Backing out first is what makes the gesture reach the adapter.
        """
        s = self.s
        # **ANY NON-MENU PHASE, NOT JUST SUBMENU.** `cb_diag_request` returns
        # immediately unless `bt_phase` is MENU, and a refused cast can leave
        # the interface in TARGET as readily as in the ability list -- the
        # first version only backed out of SUBMENU and `leave_battle` still
        # raised "the battle never exited".
        for _ in range(8):
            if s.u8("bt_phase") == BT_PHASE_MENU:
                break
            s.chord(support.BUTTON_B)
            s.nes.run_frames(10)
        self.assertEqual(
            s.u8("bt_phase"), BT_PHASE_MENU,
            f"could not return to the command menu to exit the battle; phase "
            f"is {s.u8('bt_phase')}")
        s.leave_battle()
        s.enter_battle()
        self.reach_formation()

    def settle(self, frames=150):
        """Run until the action retires, collecting the message line."""
        s, seen, last = self.s, [], None
        for _ in range(frames):
            now = support.battle_message_line(s)
            if now != last:
                seen.append(now)
                last = now
            s.nes.run_frames(1)
            if s.u8("act_stage") == 0 and \
                    s.u8("bt_phase") == BT_PHASE_MENU:
                break
        return seen

    def drive(self, applier, breaker):
        """Apply with one character, break with another. Authentic throughout.

        -> (frames at which the mark appeared, the reaction's evidence)
        """
        s = self.s
        slot = CB_ENEMY_BASE                        # the Warden
        want = self.elements.index(
            self.by[applier].get("element", "none"))
        applied_by = None
        attempts = missed = refused = casts = reentries = 0
        # **THREE COUNTERS THAT NAME THE REAL CAUSE OF A FAILURE.** "no
        # sequence completed" is true of a build whose reaction is broken, of
        # a run where the mark never stood, and of a run where the breaker
        # never owned a turn while it did -- and those are three different
        # findings. The first version reported only the attempt count, which
        # left the engine and the harness indistinguishable.
        breaker_turns = marked_turns = ready_turns = deaths = 0
        cast_log = []
        for turn in range(self.TURN_BUDGET):
            try:
                s.wait_for_a_turn(limit=300)
            except AssertionError:
                s.nes.run_frames(150)
                continue
            who = self.owner()
            rows = self.rows_of(who)

            # **A DEAD TARGET CARRIES NO MARK AND THE BATTLE NEVER ENDS.**
            # R19 clears a mark when the marked combatant is defeated, and
            # victory handling does not exist -- so once the applier has
            # killed the Warden the loop spends its whole budget on a
            # formation with nothing to mark. Measured on the ice line: 13
            # FROST casts, the mark standing on 3 turns of 120, and the
            # failure read as an application path that had stopped working.
            # Leaving and re-entering is the authentic remedy, the same one an
            # exhausted caster uses, and the count is REPORTED: a run that
            # spent itself restarting is a different result from one that did
            # not.
            if not s.u8("cb_flags", slot) & support.CB_F_ALIVE:
                deaths += 1
                self.restart_battle()
                continue

            mark, creator, _rnd, _p = s.marks()[slot]
            if breaker in rows:
                breaker_turns += 1
            if mark == want:
                marked_turns += 1
            if mark == want and creator != who and breaker in rows:
                ready_turns += 1
                before = s.u8("cb_hp_lo", slot) + 256 * s.u8("cb_hp_hi", slot)
                cat, r = self.position_of(who, breaker)
                support.battle_cast_row(s, r, cat)
                # **ACCUMULATE THE FLAGS AND CAPTURE `act_react_src`.**
                # `AF_REACTION` is in `AF_PER_ENTRY`, so the top of every
                # entry clears it -- and FLURRY is a THREE-HIT ability, so by
                # playback entries 2 and 3 have erased the reaction entry 1
                # recorded. Measured: `act_flags` 144 at stage 7, while the
                # message line read `RESONANCE   14`, the mark and its
                # metadata were consumed and 47 damage landed. The flag at
                # playback is the wrong signal for a multi-entry follow-up,
                # which is the whole reason the announcement reads
                # `act_react_src` instead.
                flags = seen_flags = react_src = None
                acc = 0
                for _ in range(140):
                    acc |= s.u8("act_flags")
                    if s.u8("act_react_src") != CB_EMPTY:
                        react_src = s.u8("act_react_src")
                    if s.u8("act_stage") == 7:
                        flags = s.u8("act_flags")
                        break
                    s.nes.run_frames(1)
                seen_flags = acc
                seen = self.settle()
                after = s.u8("cb_hp_lo", slot) + 256 * s.u8("cb_hp_hi", slot)
                # **A MISSED FOLLOW-UP IS NOT A FAILED REACTION, AND THE FIRST
                # DRAFT TREATED IT AS ONE.** R07 makes a miss unable to reach
                # the evaluation at all, so the mark is STILL STANDING and a
                # later turn can try again -- measured on the first run:
                # `flags` 129 (MSG_PENDING | MISSED), message `MISS`, HP
                # unmoved and `cb_mark` still 1. Returning there reported the
                # engine being right as a broken reaction.
                attempts += 1
                if flags is not None and flags & support.AF_MISSED:
                    missed += 1
                    continue
                return applied_by, {
                    "flags": flags, "flags_seen": seen_flags,
                    "react_src": react_src, "messages": seen,
                    "mark_after": s.u8("cb_mark", slot),
                    "meta_after": s.u8("cb_mark_meta", slot),
                    "hp_fell": before - after, "breaker_slot": who,
                    "creator": creator, "turn": turn,
                    "break_attempts": attempts, "break_misses": missed,
                    "applier_casts": casts, "reentries": reentries}

            if mark != want and applier in rows:
                cat, r = self.position_of(who, applier)
                support.battle_cast_row(s, r, cat)
                published = False
                for _ in range(30):
                    if s.u8("act_stage") != 0:
                        published = True
                        break
                    s.nes.run_frames(1)
                # **WHAT THE CAST PUBLISHED, NOT JUST THAT IT DID.** A menu
                # walk that reaches the wrong row still publishes a legal
                # action -- 026-F-R2 found exactly that when a second cast
                # resolved as DEFEND -- so the kind and the ability are
                # recorded and reported on failure.
                if published:
                    cast_log.append((s.u8("act_kind"), s.u8("act_ability")))
                self.settle()
                m, c, _r, _p = s.marks()[slot]
                if m == want:
                    applied_by = (who, turn)
                casts += 1
                continue

            self.pass_turn()
        self.fail(
            f"no {applier} -> {breaker} sequence completed in "
            f"{self.TURN_BUDGET} turns. applied={applied_by}, "
            f"{casts} applier cast(s), {reentries} battle re-entries "
            f"to refresh MP, "
            f"break attempts={attempts} of which {missed} missed, "
            f"turns the breaker owned={breaker_turns}, turns the mark "
            f"stood={marked_turns}, turns both held={ready_turns}, "
            f"target deaths={deaths}, "
            f"casts (kind, ability, flags)={cast_log}, "
            f"mark={s.marks()[slot]}")

    def check(self, applier, breaker, applied_by, got):
        self.assertIsNotNone(
            applied_by,
            f"{breaker} reacted but no {applier} cast was recorded as having "
            f"applied the mark")
        self.assertNotEqual(
            applied_by[0], got["breaker_slot"],
            "the same party member applied and consumed the mark; R06 "
            "requires different combatants")
        self.assertIsNotNone(got["flags"],
                             "the follow-up never reached playback")
        # **THE ACTION-SCOPED RECORD, NOT THE PER-ENTRY FLAG.** See `drive`.
        self.assertIsNotNone(
            got["react_src"],
            f"{breaker} did not react to the {applier} mark: {got}")
        self.assertEqual(
            got["react_src"], applied_by[0],
            f"the reaction recorded creator {got['react_src']} and the mark "
            f"was applied by slot {applied_by[0]}: {got}")
        self.assertTrue(
            got["flags_seen"] & support.AF_REACTION,
            f"AF_REACTION was never raised during the action: {got}")
        self.assertEqual(
            got["mark_after"], CB_EMPTY,
            f"the reaction left mark {got['mark_after']} on the target")
        self.assertEqual(got["meta_after"], 0,
                         "the creator metadata outlived the mark")
        self.assertGreater(got["hp_fell"], 0,
                           "the reacting action dealt no damage")
        self.assertTrue(
            any(t.startswith("RESONANCE") for t in got["messages"]),
            f"the message line never announced the reaction; it showed "
            f"{got['messages']}")

    def test_the_fire_combination_works_in_the_game(self):
        """FLAME or BLAZE leaves a fire mark; LUNGE consumes it at +50%."""
        applied_by, got = self.drive("FLAME", "LUNGE")
        self.check("FLAME", "LUNGE", applied_by, got)

    def test_the_ice_combination_works_in_the_game(self):
        """**THE ONE 026-F-R2 EXISTS FOR.** SABLE's FROST leaves an ice mark
        and WREN's FLURRY is the only ability that consumes it. Before the
        substitution no character carried FLURRY, so this mark could only
        expire -- an apparently unusable mechanic in the first encounter."""
        applied_by, got = self.drive("FROST", "FLURRY")
        self.check("FROST", "FLURRY", applied_by, got)
