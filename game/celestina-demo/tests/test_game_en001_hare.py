"""EN001-B: the approved Thorn Hare artwork, integrated into the Celestina game.

The directive's ten qualification points, as oracles. **Targeted, because the
integration is an ASSET change and the ROM proves it: bank 4, bank 5 and bank
6 are byte-for-byte the figures 025-G left, so no engine behaviour is in
scope and the engine experiments are not repeated.**

What IS in scope is everything downstream of the artwork: that it is the
approved artwork exactly, that it composites in both environments, that four
instances render, that the damage reaction blanks and restores the right
cells, and that nothing the recent corrections established has moved.
"""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
GAME = HERE.parent
REPO = GAME.parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "tools"))

import support                                           # noqa: E402

BUILD = REPO / "build"
DEMO_NAME = os.environ.get("CH002C_ROM_NAME", "CH002-C-celestina-battle-demo")
DEMO_ROM = BUILD / f"{DEMO_NAME}.nes"
DEMO_MAP = BUILD / f"{DEMO_NAME}.map"
DEMO_DBG = BUILD / f"{DEMO_NAME}.dbg"

#: **THE GAME'S OWN GENERATED TABLES, NOT THE ENGINE'S.** Since EN001-B the
#: two resource trees differ in the enemy artwork itself, so reading
#: `build/generated` here would compare the game ROM against the engine's
#: composited tiles and report a correct integration as broken.
GEN = BUILD / "generated-ch002c"

RESOURCES = pathlib.Path(os.environ.get("CH002C_RESOURCE_ROOT",
                                        GAME / "resources-ch002c"))
BATTLE = RESOURCES / "battle"
SRC = BATTLE / "en001"
ENGINE_SHEET = REPO / "assets" / "world" / "battle" / "field.battletiles"

CB_ENEMY_BASE, CB_MAX = 4, 8
CB_F_LIVE, CB_F_ALIVE = 0x01, 0x04
MEADOW, CAVERN = 0, 1
FORM_HARES = 0


def require_build():
    missing = [str(p) for p in (DEMO_ROM, DEMO_MAP, DEMO_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest(
            "run game/celestina-demo/build-ch002c.sh first; missing: "
            + ", ".join(missing))
    if not (GEN / "world_battle_data.inc").exists():
        raise unittest.SkipTest(f"no generated tables in {GEN}")


class HareSession(support.BattleSession):
    """The CH002-C ROM, booted by the engine's own battle session."""
    ARTIFACTS = staticmethod(lambda: (DEMO_ROM, DEMO_MAP, DEMO_DBG))
    REQUIRE = staticmethod(lambda: require_build())


def battle_json():
    return json.loads((BATTLE / "battle.json").read_text())


# ------------------------------------------------------- 6: the asset
class GameHostEn001HareArtwork(unittest.TestCase):
    """Points 6 and "preserve the exact 32x32 artwork"."""

    def setUp(self):
        require_build()

    def test_the_staged_sheet_reconstructs_the_authoritative_mask(self):
        """**`mask.json` IS THE AUTHORITY, NOT THE SHEET.** The delivered
        package says so, and the staging script reconstructs the Celestina
        sheet's sixteen GRUB-named tiles into a 32x32 matrix and compares it
        row by row -- so a transposed row or an off-by-one tile mapping fails
        here rather than on screen. Running the script in `--check` mode from
        the gate is what stops the committed copy drifting from the source.
        """
        r = subprocess.run(
            [sys.executable, "-I", str(REPO / "tools" / "stage_en001_hare.py"),
             "--check"], capture_output=True, text=True, cwd=REPO)
        self.assertEqual(
            r.returncode, 0,
            f"the committed Celestina sheet is not what the approved artwork "
            f"derives:\n{r.stdout}{r.stderr}")
        self.assertIn("reconstruct exactly", r.stdout)

    def test_the_celestina_sheet_is_game_owned_and_not_a_symlink(self):
        """It WAS a symlink into the engine tree. `battle.json` carries one
        `tile_sheet` key, so an enemy's artwork cannot come from a second
        file; the game owning its sheet is what confines the replacement to
        the Celestina game, which is what the directive asks."""
        sheet = BATTLE / "field.battletiles"
        self.assertFalse(sheet.is_symlink(),
                         "the Celestina sheet is still a symlink, so the "
                         "replacement would reach the engine tree")
        self.assertTrue(sheet.is_file())

    def test_the_engine_sheet_still_carries_the_placeholder(self):
        """**PRESERVE GENERIC ENGINE FIXTURES.** The engine demonstration and
        every isolated fixture keep the GRUB, and the proof is that the
        engine sheet does NOT reconstruct the Hare's mask."""
        mask = json.loads((SRC / "mask.json").read_text())
        import stage_en001_hare as st
        got = st.reconstruct(ENGINE_SHEET.read_text())
        self.assertNotEqual(
            got, mask,
            "the ENGINE sheet now carries the Thorn Hare; the replacement "
            "was supposed to be confined to the Celestina game")

    def test_the_compiled_enemy_matches_the_manifest(self):
        """Dimensions, palette slot and cell classes, from the manifest the
        artist delivered -- so a silent change to any of them fails."""
        man = json.loads((SRC / "manifest.json").read_text())
        b = battle_json()
        hare = [e for e in b["enemies"] if e["name"] == "THORN HARE"]
        self.assertEqual(len(hare), 1,
                         f"expected one THORN HARE, got "
                         f"{[e['name'] for e in b['enemies']]}")
        hare = hare[0]
        rows = len(hare["tiles"])
        cols = len(hare["tiles"][0])
        self.assertEqual([rows, cols], man["tile_grid"],
                         "the tile grid is not the delivered 4x4")
        self.assertEqual([cols * 8, rows * 8], man["native_dimensions"],
                         "the figure is not 32x32 pixels")
        self.assertEqual(hare["palette"], man["background_palette_slot"],
                         "the enemy is not in the delivered palette slot, so "
                         "its colours are not the ones that were approved")

    def test_the_cell_classes_are_the_delivered_ones(self):
        """2 clear, 2 opaque, 12 partial. **A CLEAR CELL COSTS NO VRAM WRITE
        AND NO TILE**, so this is also half of point 7's arithmetic."""
        man = json.loads((SRC / "manifest.json").read_text())
        want = man["cell_classes"]
        import stage_en001_hare as st
        tiles = dict(st.parse((BATTLE / "field.battletiles").read_text())[0])
        clear = opaque = partial = 0
        for r in range(4):
            for c in range(4):
                body = "".join(tiles[f"gru{r}{c}"])
                if set(body) == {"."}:
                    clear += 1
                elif "." not in body:
                    opaque += 1
                else:
                    partial += 1
        self.assertEqual({"clear": clear, "opaque": opaque,
                          "partial": partial}, want,
                         "the staged artwork's cell classes are not the "
                         "delivered ones")

    def test_the_environment_palettes_are_the_approved_ones(self):
        """**NO NEW PALETTE.** The directive forbids one, and the manifest
        names the codes the artwork was approved against -- so this compares
        the authored environments against them rather than taking "palette 2"
        on trust."""
        man = json.loads((SRC / "manifest.json").read_text())
        b = battle_json()
        slot = man["background_palette_slot"]
        for env in b["environments"]:
            name = env["name"]
            if name not in man["environment_palette_codes"]:
                continue
            want = [c.upper() for c in man["environment_palette_codes"][name]]
            got = [str(c).upper() for c in env["palettes"][slot]]
            with self.subTest(environment=name):
                self.assertEqual(
                    got, want,
                    f"{name}'s palette {slot} is {got}, and the artwork was "
                    f"approved against {want}")

    def test_the_chr_cost_did_not_grow(self):
        """Point 6. The Hare occupies the same sixteen named cells the
        placeholder did, so the sheet gains no tile -- and the compiled
        result must still fit the same three background banks."""
        import re
        log = (GEN / "world_battle_data.inc")
        self.assertTrue(log.exists())
        t = log.read_text()
        banks = len(re.findall(r"^bt_env_tiles_\d+:$", t, re.M))
        self.assertEqual(banks, 2, "the environment count changed")
        # The authored sheet must name exactly the tiles it did before.
        import stage_en001_hare as st
        eng = dict(st.parse(ENGINE_SHEET.read_text())[0])
        game = dict(st.parse((BATTLE / "field.battletiles").read_text())[0])
        self.assertEqual(
            sorted(eng), sorted(game),
            "the Celestina sheet names a different set of tiles than the "
            "engine's, so the CHR arithmetic is no longer comparable")


# -------------------------------------------- 1-5: what reaches the screen
class GameEmulatedEn001Hare(unittest.TestCase):
    """Points 1 to 5, read from the NAMETABLE of the game ROM."""

    #: Read by `_Battle.set_selection`, so the scene-to-CHR-unit lookup
    #: comes from the build under test rather than from the engine's.
    BATTLE_GEN = GEN

    @classmethod
    def setUpClass(cls):
        require_build()

    def setUp(self):
        self.s = HareSession()
        self.scene, self.env_tiles, self.ranges = \
            support.battle_scene_tables(GEN)
        self.res = battle_json()

    def states(self):
        sel = self.s.u8("bt_sel")
        return support.battle_enemy_states(
            self.s, self.scene, self.env_tiles, self.ranges,
            sel & 0x0F, sel >> 4)

    def select(self, env, form):
        """**`set_selection` IS THE ONE DEFINITION OF A SELECTION CHANGE**, and
        reusing it matters more here than anywhere: it raises BT_F_NEWFORM on
        a formation change exactly as `bt_next_form` does, and an instrumented
        helper that wrote `bt_sel` alone would drive a formation change the
        engine read as an environment change -- with every composition
        assertion below still passing. It needs `self.res` and reads the scene
        CHR table, so both are pointed at the GAME's own build.
        """
        from test_emulated_battle import _Battle
        _Battle.set_selection(self, env, form)

    def test_four_hares_composite_completely_in_both_environments(self):
        """Points 1 and 2 together: the artwork is correct in MEADOW and in
        CAVERN, and FOUR instances of it render.

        `C` means every one of that enemy's composited cells holds the tile
        the compiler emitted for it. The same classification the engine's own
        animation oracle uses, against the GAME's generated tables.
        """
        self.s.enter_battle()
        self.s.wait_for_a_turn()
        for env, name in ((MEADOW, "MEADOW"), (CAVERN, "CAVERN")):
            with self.subTest(environment=name):
                self.select(env, FORM_HARES)
                self.s.nes.run_frames(8)
                st = self.states()
                self.assertEqual(
                    len(st), 4,
                    f"{name} renders {len(st)} Thorn Hare(s), not four")
                self.assertEqual(
                    st, ["C"] * 4,
                    f"in {name} the four Thorn Hares read {st}; every cell "
                    f"must hold the composited tile the compiler emitted")

    def test_every_hare_cell_is_the_composited_tile_and_not_the_terrain(self):
        """**AN ALL-TRANSPARENT ENEMY WOULD ALSO READ `C` IF NOTHING WERE
        COMPOSITED AT ALL**, so this asserts the enemy's cells actually
        DIFFER from the battlefield underneath. 2 of the Hare's 16 cells are
        CLEAR and carry no tile; the other 14 are in the list."""
        self.s.enter_battle()
        self.s.wait_for_a_turn()
        self.select(MEADOW, FORM_HARES)
        self.s.nes.run_frames(8)
        cells = self.scene[(MEADOW, FORM_HARES)]
        first, count = self.ranges[FORM_HARES][0]
        differ = 0
        for col, row, tile in cells[first:first + count]:
            under = self.env_tiles[MEADOW][row * 32 + col]
            if tile != under:
                differ += 1
        self.assertGreater(
            differ, 0,
            "every composited cell equals the terrain beneath it, so nothing "
            "was actually drawn")
        self.assertEqual(
            count, 14,
            f"the first Hare occupies {count} cells; the delivered artwork "
            f"has 2 CLEAR cells of 16, which carry no tile at all")

    def test_a_struck_hare_leaves_the_screen_and_comes_back(self):
        """Points 3 and 4, single-target. The reaction blanks the struck
        creature's own cells and restores them -- on the Hare's artwork,
        which has a different cell set from the placeholder's."""
        from test_emulated_enemy_ai import EmulatedEnemyArtwork as E
        self.s.enter_battle()
        self.s.wait_for_a_turn()
        self.select(MEADOW, FORM_HARES)
        self.s.nes.run_frames(8)

        struck, mask, armed, seen = self.drive_reaction()
        self.assertTrue(struck, "no party attack ever struck a Thorn Hare")
        self.assertTrue(armed,
                        f"the struck set was 0b{mask:04b} and no reaction "
                        f"ever armed")
        for i in sorted(struck):
            with self.subTest(hare=i):
                self.assertIn("B", seen[i],
                              f"Thorn Hare {i} was struck and its artwork "
                              f"never left the screen: {seen[i]}")
                self.assertEqual(
                    seen[i][-1], "C",
                    f"Thorn Hare {i} did not come back: {seen[i]}")

    def drive_reaction(self, group=False):
        """-> (struck set, mask, whether a reaction armed, per-enemy states).

        Shares the engine oracle's SHAPE deliberately: the struck mask is
        written by `do_apply` 48 frames before `bt_hurt_tick` arms the
        countdown, so a fixed window from the mask closes before the artwork
        ever leaves -- which reported a correct engine as broken once already.
        """
        s = self.s
        t = support.ability_tables(GEN)
        actor = s.u8("act_actor")
        present = [i for i in range(CB_ENEMY_BASE, CB_ENEMY_BASE + 4)
                   if s.u8("cb_flags", i) & CB_F_LIVE]
        for i in present:                    # nothing may die mid-reaction
            s.nes.ram[(s.addr("cb_hp_lo") + i) & 0x07FF] = 0xFF
            s.nes.ram[(s.addr("cb_hp_hi") + i) & 0x07FF] = 0x03
            s.nes.ram[(s.addr("cb_eres") + i) & 0x07FF] = 0
        if group:
            spell = next((i for i in range(len(t["kind"]))
                          if t["tmode"][i] == support.TM_ALL_FOES), None)
            if spell is None:
                self.skipTest("no authored ability targets all foes")
            s.nes.ram[(s.addr("cb_emag") + actor) & 0x07FF] = 40
            s.nes.ram[(s.addr("cb_mp_lo") + actor) & 0x07FF] = 99
            s.nes.ram[(s.addr("cb_mp_hi") + actor) & 0x07FF] = 0
            s.nes.ram[s.addr("act_ability") & 0x07FF] = spell
            s.nes.ram[s.addr("act_kind") & 0x07FF] = (
                support.BT_CMD["MAGIC"] if t["kind"][spell] == 1
                else support.BT_CMD["SKILL"])
            s.nes.ram[s.addr("act_target") & 0x07FF] = present[0]
            s.nes.ram[s.addr("bt_flags") & 0x07FF] = (
                s.u8("bt_flags") | support.BT_F_ALL)
            s.nes.ram[s.addr("act_stage") & 0x07FF] = 1
        else:
            s.chord(support.BUTTON_A)        # ATTACK -> targeting
            s.chord(support.BUTTON_A)        # confirm

        mask, struck = 0, set()
        for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES):
            s.nes.run_frames(1)
            m = s.u8("bt_ehit")
            if m:
                mask, struck = m, {i for i in range(4) if m & (1 << i)}
                break

        seen = [[] for _ in range(4)]
        armed = False
        for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                       + support.BT_HURT_FRAMES + 8):
            s.nes.run_frames(1)
            mask |= s.u8("bt_ehit")
            reacting = (s.u8("anm_kind") == 1
                        and s.u8("anm_timer") > support.BT_HURT_HIDE)
            for i, st in enumerate(self.states()):
                if not seen[i] or seen[i][-1] != st:
                    seen[i].append(st)
            if reacting:
                armed = True
            elif armed and not s.u8("bt_ehit"):
                break
        struck = {i for i in range(4) if mask & (1 << i)}
        return struck, mask, armed, seen

    def test_every_hare_a_group_ability_strikes_reacts(self):
        """Point 4, group. The correction 025-F made, on the new artwork."""
        self.s.enter_battle()
        self.s.wait_for_a_turn()
        self.select(MEADOW, FORM_HARES)
        self.s.nes.run_frames(8)
        struck, mask, armed, seen = self.drive_reaction(group=True)
        self.assertGreater(
            len(struck), 1,
            f"the group ability struck {sorted(struck)} -- fewer than two "
            f"Thorn Hares, so this measures nothing about group reactions")
        self.assertTrue(armed, "no reaction ever armed")
        for i in sorted(struck):
            with self.subTest(hare=i):
                self.assertIn("B", seen[i],
                              f"Thorn Hare {i} was struck and never left the "
                              f"screen: {seen[i]}")
                self.assertEqual(seen[i][-1], "C",
                                 f"Thorn Hare {i} did not come back: "
                                 f"{seen[i]}")

    def test_a_defeated_hares_artwork_is_removed_and_stays_removed(self):
        """Point 5, **INVERTED AT 027-C, AND THE FAILURE WAS THE FEATURE.**

        EN001-B asserted the opposite: that a defeated hare's cells hold the
        composited tile afterwards, because no defeat presentation existed and
        nothing erased a dead combatant's artwork. 027-C is the correction of
        exactly that inherited limitation -- the delegation names it -- so the
        promise this test made expired the day the removal arrived.

        What it asserts now is the new contract and it is STRICTER: the cells
        hold the BATTLEFIELD's own tiles, and they still do after a further
        delay, so a removal that was merely the reaction's transient blank
        would fail here when the restore put the creature back.
        """
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        self.select(MEADOW, FORM_HARES)
        s.nes.run_frames(8)
        present = [i for i in range(CB_ENEMY_BASE, CB_ENEMY_BASE + 4)
                   if s.u8("cb_flags", i) & CB_F_LIVE]
        self.assertGreaterEqual(len(present), 1)
        victim = present[0]
        # One HP, so the next landed hit defeats it.
        s.nes.ram[(s.addr("cb_hp_lo") + victim) & 0x07FF] = 1
        s.nes.ram[(s.addr("cb_hp_hi") + victim) & 0x07FF] = 0

        killed = False
        for _ in range(8):
            s.chord(support.BUTTON_A)
            s.chord(support.BUTTON_A)
            for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                           + support.BT_HURT_FRAMES + 16):
                s.nes.run_frames(1)
                if not (s.u8("cb_flags", victim) & CB_F_ALIVE):
                    killed = True
                if killed and s.u8("bt_ehit") == 0 \
                        and s.u8("anm_kind") == 0:
                    break
            if killed:
                break
        self.assertTrue(killed, "no attack ever defeated a Thorn Hare")
        s.nes.run_frames(30)
        idx = victim - CB_ENEMY_BASE
        st = self.states()
        self.assertEqual(
            st[idx], "B",
            f"the defeated Thorn Hare's cells read {st[idx]!r}; 027-C "
            f"requires its artwork be GONE and the battlefield restored "
            f"underneath it")
        # **AND IT STAYS GONE.** The removal reuses the reaction's blank, so a
        # restore that still ran would put the creature back a few frames
        # later -- which is the one way this could be wrong while looking
        # right at a single sample.
        s.nes.run_frames(90)
        st = self.states()
        self.assertEqual(
            st[idx], "B",
            f"the defeated Thorn Hare came back: its cells read {st[idx]!r} "
            f"ninety frames after the removal")

    def test_the_paint_costs_no_more_than_the_placeholder_did(self):
        """Point 7, and it is arithmetic the compiler already settled.

        **THE HARE OCCUPIES THE SAME NUMBER OF CELLS THE PLACEHOLDER DID**,
        14 of 16 with two CLEAR, so a blank pass costs `14 + Q_CMD_HEADER`
        and a repaint the same -- unchanged, and far inside the 84-byte
        budget. The scene's own VRAM write count is the compiler's figure and
        is asserted here so a future artwork change that adds cells fails
        with the reason rather than with a refused command.
        """
        cells = self.scene[(MEADOW, FORM_HARES)]
        self.assertEqual(
            len(cells), 56,
            f"MEADOW/FOUR HARES writes {len(cells)} cells; the placeholder's "
            f"formation wrote 56 and the artwork was a like-for-like "
            f"replacement")
        for i, (first, count) in enumerate(self.ranges[FORM_HARES]):
            with self.subTest(hare=i):
                self.assertEqual(count, 14, "a Hare occupies 14 cells")
                self.assertLessEqual(
                    count + 4, 84,
                    "one paint pass exceeds the frame's whole queue budget")

    def test_a_battle_with_reactions_refuses_nothing_and_misses_no_deadline(
            self):
        """Point 7's runtime half, on the GAME ROM.

        The compiled arithmetic above says the paint FITS; this says nothing
        was actually refused and no frame deadline was missed while four
        Hares were struck and restored. `wtext_refused`, `wtext_bad` and
        `missed_count` are the engine's own counters -- the oracle rather
        than an inference.
        """
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        self.select(MEADOW, FORM_HARES)
        s.nes.run_frames(8)
        before = (s.u8("wtext_refused"), s.u8("wtext_bad"),
                  s.u8("missed_count"))
        struck, mask, armed, _seen = self.drive_reaction(group=True)
        self.assertTrue(armed, "no reaction ran, so this measured nothing")
        self.assertGreater(len(struck), 1,
                           "fewer than two Hares were struck")
        after = (s.u8("wtext_refused"), s.u8("wtext_bad"),
                 s.u8("missed_count"))
        self.assertEqual(
            after, before,
            f"wtext_refused / wtext_bad / missed_count moved from {before} "
            f"to {after} while {len(struck)} Thorn Hares were struck and "
            f"restored")

    def test_the_ability_cost_display_is_unaffected(self):
        """Point 8. The artwork integration must not have disturbed the
        correction 025-G landed, so the suffix is read from the GAME ROM's
        nametable against the GAME's own generated table.

        **THE ROWS COME FROM THE SPLIT TABLE AS OF F6-UI-001.** MAGIC lists
        only the character's magic now, so comparing its rendered rows against
        the first four of the UNSPLIT authored list compares a correct menu
        against the wrong expectation -- measured as row 1 rendering BLAZE's
        suffix where FLURRY's was expected. The premise expired with the
        split; the oracle is otherwise unchanged.
        """
        s = self.s
        s.enter_battle()
        s.wait_for_a_turn()
        self.assertTrue(support.battle_open_category(s, 0),
                        "the acting character is not offered MAGIC")
        self.assertEqual(s.u8("bt_phase"), support.BT_PHASE["SUBMENU"],
                         "the ability list did not open")
        t = support.ability_tables(GEN)
        cost_tiles, charge_tiles = support.ability_cost_tiles(GEN)
        actor = s.u8("act_actor")
        char = s.u8("pty_id", actor)
        rows = [support.ability_at_menu_position(char, (0, r), gen=GEN)
                for r in range(support.BT_SUB_COUNT)]
        seen, want = [], []
        for row in range(support.BT_SUB_COUNT):
            aid = rows[row]
            if aid == support.AB_EMPTY:
                exp = [support.wtext_tile(" ")] * 3
            else:
                exp = list(cost_tiles[aid])
                if t["ckind"][aid] == support.CK_LIMITED:
                    nib = s.u8("cb_limit", actor)
                    left = ((nib >> 4) if t["cslot"][aid] else (nib & 0x0F))
                    exp[1:] = charge_tiles[left]
            want.append(exp)
            r = support.BT_UI_ROW + 1 + row
            c0 = support.BT_MENU_COL + support.BT_MENU_LABEL
            seen.append([s.nes.ppu.vram_read(0x2000 + r * 32 + c0 + i)
                         for i in range(support.BT_MENU_COST)])
        self.assertEqual(
            seen, want,
            "the ability rows' cost suffixes do not match the game's own "
            "generated table")
        self.assertNotIn(support.wtext_tile("?"),
                         [x for row in seen for x in row],
                         "a row shows the `X??` placeholder")


if __name__ == "__main__":
    unittest.main()
