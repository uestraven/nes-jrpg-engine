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
        s.chord(support.BUTTON_DOWN)            # MAGIC
        s.chord(support.BUTTON_A)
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
