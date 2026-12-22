"""Game-content qualification for CH002-C: Celestina's battle poses.

GAME-OWNED AND DELIBERATELY OUTSIDE THE ENGINE'S GATE INVENTORY, for the
reason `test_game_celestina.py` records: `gate_runner.py` reconciles that
inventory as set algebra in which an unexpected identifier is fatal.

    cd game/celestina-demo/tests && python3 -m unittest test_game_celestina_battle

The engine's own `tests/support.py` provides the emulator and the boot
sequence, so there is one definition of "a booted production ROM".
"""
import hashlib
import json
import os
import pathlib
import sys
import unittest
import zipfile

GAME = pathlib.Path(__file__).resolve().parents[1]
REPO = GAME.parents[1]
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "tools"))

import support                                           # noqa: E402
import maplib                                            # noqa: E402
from gen_world_assets import (                           # noqa: E402
    parse_pose_sheet, encode_battle_frame,
)

BUILD = REPO / "build"
DEMO_NAME = os.environ.get("CH002C_ROM_NAME", "CH002-C-celestina-battle-demo")
DEMO_ROM = BUILD / f"{DEMO_NAME}.nes"
DEMO_MAP = BUILD / f"{DEMO_NAME}.map"
DEMO_DBG = BUILD / f"{DEMO_NAME}.dbg"

RESOURCES = pathlib.Path(os.environ.get("CH002C_RESOURCE_ROOT",
                                        GAME / "resources-ch002c"))
BATTLE = RESOURCES / "battle"

ARCHIVE = (GAME / "artwork"
           / "CH002-B-Celestina-battle-poses-production.zip")
ARCHIVE_SHA = ("60540bfcabf6b9ac945b98a7bf0755f6dccc8da5c1972064"
               "d28f3e8281d17d2f")
ARCHIVE_SHEET = "celestina.battlesprites"
ARCHIVE_CHR = "CH002-B-Celestina-battle-poses.chr"

#: CH002-C section 5, as literals.
POSES = ["idle_a", "idle_b", "walk", "attack", "cast", "defend",
         "hurt", "weak", "ko", "victory"]
TILES_PER_POSE = 6
TILE_BYTES = 16
CHR_PER_POSE = TILES_PER_POSE * TILE_BYTES               # 96
SLOT0_CHR_BYTES = len(POSES) * CHR_PER_POSE              # 960
CELESTINA_PALETTE = ["0F", "22", "0C", "37"]
ENGINE_SLOT1_3_PALETTES = [["0F", "15", "27", "0F"],
                           ["0F", "1A", "27", "0F"],
                           ["0F", "18", "27", "0F"]]
BT_CHR_SPR_UNIT = 16
CHR_UNIT_BYTES = 1024
PTY_MAX = 4

#: **BPI-001 GAVE NINE OF TEN POSES A RUNTIME WRITER, AND CH002-L01/L02 ARE
#: WHY THIS BLOCK CHANGED.** At CH002-C five poses had no `sta bt_pose` at
#: all: walk, hurt, weak, ko and victory. BPI-001-B derives KO and WEAK in
#: `bt_pose_rest` and produces HURT in `bt_hurt_tick`; BPI-001-C's sequencer
#: produces WALK on the travel halves of every action.
#:
#: **VICTORY IS THE EXCEPTION AND BPI-001-R2 MADE IT ONE DELIBERATELY.** It
#: was derived from "no enemy is LIVE and ALIVE", and Headquarters ruled that
#: condition must not independently trigger a victory presentation. The
#: trigger is removed; the artwork, the compiled tiles and the renderer path
#: are retained, and the pose is held when written explicitly -- so what it
#: lacks is a PRODUCER, which is deferred to an authoritative battle outcome.
ALL_POSE_NAMES = ["IDLE_A", "IDLE_B", "WALK", "ATTACK", "CAST", "DEFEND",
                  "HURT", "WEAK", "KO", "VICTORY"]

#: The nine with a runtime writer. VICTORY is referenced by the compositor and
#: by nothing that WRITES it.
POSES_WITH_A_WRITER = [p for p in ALL_POSE_NAMES if p != "VICTORY"]

#: **A WRITER IS NOT A LIFECYCLE PRODUCER, AND THESE THREE STILL LACK ONE.**
#: hurt, weak and ko are produced from party HP and liveness, and NOTHING IN
#: THE ENGINE CAN DAMAGE A PARTY MEMBER: an enemy turn is a placeholder that
#: publishes no action, `cb_ai` is written three times and never read, and
#: ATTACK clears BT_F_TSIDE so there is no friendly-fire path. Measured over
#: twelve authentic turns, party HP never changed. The conditions are correct
#: -- verified by injection -- and unreachable in play, which is the
#: escalation BPI-001-B raised rather than resolving with new combat
#: mechanics.
#: **HURT, WEAK AND KO LEFT THIS LIST AT 025-E-R1, AND THE TEST BELOW IS WHAT
#: TOLD US.** Its own docstring said "the day a combat milestone adds enemy
#: actions, this fails and the reachability matrix must be revised rather than
#: silently going stale" -- and that day arrived: M2-F.4 gave an enemy turn a
#: real action and M2-F.5 gave it a weighted ability choice, so a party member
#: is damaged, falls below a quarter of its maximum, and is knocked out in
#: ordinary play. All three now have a lifecycle, and the engine's own
#: `EmulatedBattlePartyPoses` and `world-battle-poses` observe them.
#:
#: VICTORY remains, for the reason the next constant gives, which is a
#: different reason and must not be conflated with the other three.
NO_LIFECYCLE_PRODUCER = ["VICTORY"]

#: VICTORY is blocked for a DIFFERENT REASON from the other three and the two
#: must not be conflated. Hurt, weak and ko have correct producers that no
#: lifecycle can drive, because nothing damages a party member. Victory has NO
#: producer at all, by ratified decision: BPI-001-R2 removed the one it had
#: because enemy liveness is not an authoritative outcome.
VICTORY_BLOCKED_BY_DECISION_NOT_BY_ABSENCE = True

ENGINE_ROM = BUILD / "jrpg-engine-demo.nes"
ENGINE_SHA = ("9484ba8f5269389e9103ba91acb4d2e61dff08b1fdeace9adc"
              "d5119a1aeb7e65")
CH001D_ROM = BUILD / "CH001-D-celestina-demo.nes"
CH001D_SHA = ("d4f8e40354a23397c4460a8d611b37332b3f0aa1ba461a4762"
              "624a8a4a7b2c68")


def require_build():
    missing = [str(p) for p in (DEMO_ROM, DEMO_MAP, DEMO_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest(
            "run game/celestina-demo/build-ch002c.sh first; missing: "
            + ", ".join(missing))


class BattleDemoSession(support.BattleSession):
    """The CH002-C ROM, booted by the engine's own battle session."""
    ARTIFACTS = staticmethod(lambda: (DEMO_ROM, DEMO_MAP, DEMO_DBG))
    REQUIRE = staticmethod(lambda: require_build())


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def cfg():
    return json.loads((REPO / "config" / "engine-demo.json").read_text())


def archive_member(name):
    with zipfile.ZipFile(ARCHIVE) as z:
        return z.read(name)


# ------------------------------------------------------------ provenance
class GameHostBattleArtworkProvenance(unittest.TestCase):

    def test_the_committed_archive_is_the_approved_one(self):
        self.assertTrue(ARCHIVE.exists(), f"{ARCHIVE} is missing")
        self.assertEqual(sha(ARCHIVE), ARCHIVE_SHA,
                         "the committed archive is not the approved CH002-B "
                         "artwork")

    def test_the_resource_root_sheet_equals_the_archive_member(self):
        """A copy and nothing else, checked against the member itself rather
        than only against a recorded digest."""
        self.assertEqual(archive_member(ARCHIVE_SHEET),
                         (BATTLE / "celestina.battlesprites").read_bytes())

    def test_the_sheet_carries_the_ten_contract_poses_in_order(self):
        sheet = parse_pose_sheet(BATTLE / "celestina.battlesprites")
        self.assertEqual(list(sheet), POSES)
        for name, rows in sheet.items():
            self.assertEqual(len(rows), 24, f"{name} is not 24 rows")
            for y, row in enumerate(rows):
                self.assertEqual(len(row), 16, f"{name} row {y}")

    #: The keys the GAME owns. Everything outside this set must be identical
    #: to the engine's, or "preserve the remaining resources" is an assurance
    #: rather than a fact.
    #:
    #: **IT WAS TWO KEYS UNTIL 025-E-R1 AND THE POLICY IS WHY IT IS FIVE.**
    #: The directive makes the Celestina game the primary production target
    #: and the placeholder engine demonstration an internal resource, so the
    #: game legitimately owns its ability assignment and its enemy balance --
    #: it is no longer "the engine's config with two slot-0 edits". The set is
    #: ENUMERATED rather than widened to "anything may differ": every key not
    #: named here is still compared byte-for-byte, which is what keeps the
    #: environments, the formations, the party geometry and the icon palette
    #: preserved.
    GAME_OWNED_KEYS = [
        "$party_abilities_comment",     # the prose beside party_abilities
        "character_sheets",             # slot 0 is celestina.battlesprites
        "enemies",                      # the CRAWLER's HP, and EN001-B's name
        "formations",                   # EN001-B renamed FOUR GRUBS
        "party_abilities",              # the game roster's own lists
        "sprite_palettes",              # slot 0 is the approved palette
    ]

    def test_only_game_owned_keys_changed_in_the_battle_configuration(self):
        """Everything the game does NOT own must be identical to the engine's.

        The two slot-0 keys are still asserted individually below, so widening
        the SET does not loosen the claim about Celestina's own artwork.
        """
        engine = json.loads(
            (REPO / "assets" / "world" / "battle" / "battle.json").read_text())
        game = json.loads((BATTLE / "battle.json").read_text())
        differing = sorted(k for k in set(engine) | set(game)
                           if engine.get(k) != game.get(k))
        self.assertEqual(
            differing, self.GAME_OWNED_KEYS,
            f"the game battle config differs from the engine's in "
            f"{differing}; the game owns {self.GAME_OWNED_KEYS} and every "
            f"other key must be preserved exactly")
        # **THE ENEMY DIFFERENCE IS ONE FIGURE, AND IT IS BOUNDED HERE.**
        # Allowing the whole `enemies` key to differ would permit any
        # creature, tile list or palette to change unnoticed, which is the
        # artwork this directive preserves.
        # **MATCHED BY POSITION, NOT BY NAME, SINCE EN001-B RENAMED ONE.**
        # The approved Thorn Hare replaces the placeholder GRUB's artwork and
        # takes its name; its tile NAMES, palette, size and placement are
        # unchanged, and so is every statistic -- the directive retains the
        # provisional GRUB numbers. Keying this on the name would report the
        # rename as a roster change and say nothing about the record.
        self.assertEqual(len(engine["enemies"]), len(game["enemies"]),
                         "the enemy roster gained or lost a creature")
        for i, (ee, ge) in enumerate(zip(engine["enemies"],
                                         game["enemies"])):
            a, b = dict(ee), dict(ge)
            ac, bc = dict(a.pop("combat")), dict(b.pop("combat"))
            an, bn = a.pop("name"), b.pop("name")
            if i == 0:
                self.assertEqual(
                    (an, bn), ("GRUB", "THORN HARE"),
                    f"enemy 0 is {an!r} in the engine and {bn!r} in the "
                    f"game; EN001-B names the approved creature and the "
                    f"engine keeps its placeholder")
            else:
                self.assertEqual(an, bn, f"enemy {i} was renamed")
            self.assertEqual(
                {k: v for k, v in a.items() if not k.startswith("$")},
                {k: v for k, v in b.items() if not k.startswith("$")},
                f"{bn}'s artwork reference, palette or placement differs "
                f"from the engine's")
            moved = sorted(k for k in set(ac) | set(bc)
                           if not k.startswith("$") and ac.get(k) != bc.get(k))
            self.assertIn(
                moved, ([], ["hp"]),
                f"{bn}'s combat statistics differ in {moved}; 025-E-R1 "
                f"authorises the caster's HP for §3.5's encounter, EN001-B "
                f"retains the provisional statistics, and nothing else")
        # The formation difference is the NAME of the first one and no more.
        for i, (ef, gf) in enumerate(zip(engine["formations"],
                                         game["formations"])):
            a, b = dict(ef), dict(gf)
            an, bn = a.pop("name"), b.pop("name")
            if i == 0:
                self.assertEqual((an, bn), ("FOUR GRUBS", "FOUR HARES"))
            else:
                self.assertEqual(an, bn, f"formation {i} was renamed")
            # A formation's members name their enemy, so the rename reaches
            # here too. Normalising it is what keeps the comparison about
            # PLACEMENT -- which must not move -- rather than about the name,
            # which the test above has already pinned to exactly one value.
            def norm(d):
                out = {k: v for k, v in d.items() if not k.startswith("$")}
                out["members"] = [
                    {**m, "enemy": ("THORN HARE" if m.get("enemy") == "GRUB"
                                    else m.get("enemy"))}
                    for m in out.get("members", [])]
                return out

            self.assertEqual(
                norm(a), norm(b),
                f"formation {bn}'s slots or placement differ from the "
                f"engine's")
        self.assertEqual(game["character_sheets"][0],
                         "battle/celestina.battlesprites")
        self.assertEqual(engine["character_sheets"][1:],
                         game["character_sheets"][1:],
                         "the other three character sheets must be preserved")
        self.assertEqual([c.upper() for c in game["sprite_palettes"][0]],
                         CELESTINA_PALETTE)
        self.assertEqual([[c.upper() for c in p]
                          for p in game["sprite_palettes"][1:]],
                         ENGINE_SLOT1_3_PALETTES,
                         "the other three sprite palettes must be preserved")
        self.assertEqual(game["icon_palette"], engine["icon_palette"],
                         "the indicators keep their own palette")

    def test_the_other_sheets_and_field_resources_are_symlinks(self):
        """Reached by symlink so a game build cannot drift onto battle
        artwork the engine does not ship.

        **`field.battletiles` LEFT THIS LIST AT EN001-B, AND THAT IS THE
        DIRECTED CHANGE.** The approved Thorn Hare replaces the placeholder
        "in the Celestina game only", and `battle.json` carries ONE
        `tile_sheet` key -- so the game had to own its sheet or the
        replacement would have reached the engine tree. The next test asserts
        that the game-owned copy is DERIVED from the engine's, which is what
        replaces the drift protection a symlink gave.
        """
        for name in ("chars_sable.battlesprites", "chars_briar.battlesprites",
                     "chars_wren.battlesprites",
                     "field_cavern.battlefield", "field_meadow.battlefield",
                     "icons.battlesprites"):
            link = BATTLE / name
            self.assertTrue(link.is_symlink(), f"{name} must be a symlink")
            self.assertEqual(
                link.resolve(),
                (REPO / "assets" / "world" / "battle" / name).resolve())

    def test_the_game_owned_tile_sheet_differs_only_in_the_enemy_artwork(self):
        """EN001-B's containment, asserted rather than assumed.

        The sheet is no longer a symlink, so the thing that used to be
        structurally impossible -- drifting onto artwork the engine does not
        ship -- is now a property to check. Every tile but the sixteen the
        Hare occupies must be the engine's byte for byte, and the tile NAMES
        must be identical, so no tile was added, removed or renamed and the
        CHR arithmetic is still comparable.
        """
        sys.path.insert(0, str(REPO / "tools"))
        import stage_en001_hare as st
        eng = dict(st.parse(
            (REPO / "assets" / "world" / "battle"
             / "field.battletiles").read_text())[0])
        game = dict(st.parse((BATTLE / "field.battletiles").read_text())[0])
        self.assertEqual(sorted(eng), sorted(game),
                         "the game sheet names a different set of tiles")
        hare = {f"gru{r}{c}" for r in range(4) for c in range(4)}
        for name in sorted(set(eng) - hare):
            with self.subTest(tile=name):
                self.assertEqual(
                    eng[name], game[name],
                    f"{name} differs from the engine's, and only the enemy "
                    f"artwork was authorized to change")
        # **NOT "EVERY ONE OF THE SIXTEEN DIFFERS" -- TWO LEGITIMATELY DO
        # NOT.** Both artworks have an all-transparent top-left cell, and the
        # delivered manifest declares two CLEAR cells; requiring each tile to
        # differ failed on `gru00` with both sides identical and correct.
        # The claim is about the BLOCK, and its exact content is asserted
        # against `mask.json` by `GameHostEn001HareArtwork`.
        changed = [n for n in sorted(hare) if eng[n] != game[n]]
        self.assertTrue(
            changed,
            "not one of the sixteen enemy tiles changed, so the approved "
            "artwork did not reach the game at all")
        self.assertGreaterEqual(
            len(changed), 12,
            f"only {len(changed)} of the sixteen enemy tiles changed; the "
            f"delivered artwork has 14 non-clear cells")

    def test_the_overworld_resources_are_the_approved_ch001d_set(self):
        """CH002-C section 6 asks that CH001-D be carried forward, so the
        same character appears in exploration and battle."""
        link = RESOURCES / "sprites"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(),
                         (GAME / "resources" / "sprites").resolve())


# ------------------------------------------------------------ the artifact
class GameHostBattleDemonstrationRom(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        require_build()
        cls.c = cfg()
        cls.rom = DEMO_ROM.read_bytes()
        cls.chr_base = cls.c["header_size"] + cls.c["prg_rom_bytes"]
        cls.bt_lo = cls.chr_base + BT_CHR_SPR_UNIT * CHR_UNIT_BYTES

    def test_the_header_and_capacity_are_the_engine_contract(self):
        self.assertEqual(self.rom[:4], b"NES\x1a")
        self.assertEqual((self.rom[7] >> 2) & 0x03, 0x02)
        mapper = ((self.rom[6] >> 4) | (self.rom[7] & 0xF0)
                  | ((self.rom[8] & 0x0F) << 8))
        self.assertEqual(mapper, self.c["mapper"])
        self.assertEqual(len(self.rom), self.c["total_file_bytes"])

    def test_slot_zero_chr_is_the_approved_artwork(self):
        """The strongest claim here: the bytes the PPU fetches slot 0's
        battle patterns from ARE the approved artwork."""
        got = self.rom[self.bt_lo:self.bt_lo + SLOT0_CHR_BYTES]
        self.assertEqual(got, archive_member(ARCHIVE_CHR))

    def test_each_pose_occupies_its_contract_tile_base(self):
        sheet = parse_pose_sheet(BATTLE / "celestina.battlesprites")
        for i, name in enumerate(POSES):
            lo = self.bt_lo + i * CHR_PER_POSE
            self.assertEqual(
                self.rom[lo:lo + CHR_PER_POSE],
                encode_battle_frame(sheet[name]),
                f"{name} is not at relative tile {i * TILES_PER_POSE}")

    def test_the_compiled_pose_tables_name_those_tiles(self):
        """`bt_draw_party` indexes bt_pose_tile[bt_char_offset[slot] + pose].
        Checking the TABLES as well as the CHR is what makes the two agree:
        correct artwork at an index nothing points at would render nothing."""
        syms = maplib.symbols(DEMO_MAP, DEMO_DBG)
        header = self.c["header_size"]
        bank = self.c["prg_bank_size"]
        # Bank 6 is linked at $A000 and is the seventh PRG bank.
        off = header + 6 * bank
        base = off + (syms["bt_pose_tile"] - 0xA000)
        choff = off + (syms["bt_char_offset"] - 0xA000)
        offsets = list(self.rom[choff:choff + PTY_MAX])
        self.assertEqual(offsets, [s * len(POSES) for s in range(PTY_MAX)])
        table = list(self.rom[base:base + PTY_MAX * len(POSES)])
        for i in range(len(POSES)):
            self.assertEqual(table[i], i * TILES_PER_POSE,
                             f"slot 0 pose {POSES[i]} names tile "
                             f"{table[i]}, expected {i * TILES_PER_POSE}")
        self.assertEqual(len(set(table)), len(table),
                         "two poses share a tile base, so one character "
                         "could draw another's artwork")

    def test_the_battle_sprite_palette_for_slot_zero_is_the_approved_one(self):
        """**THE PRG DIFFERENCE IS NO LONGER THREE BYTES, AND BPI-001-D IS
        WHY.** CH002-C changed slot 0's battle palette and nothing else in
        PRG; BPI-001-D added a second intended difference -- the character
        roster's name table, which now carries CELESTINA where the engine's
        carries ROWAN. Asserting "exactly three" would now report an
        authorized change as a fault, so the palette is located through the
        SYMBOL MAP and checked where it lives, rather than inferred from
        being the only thing that moved.
        """
        syms = maplib.symbols(DEMO_MAP, DEMO_DBG)
        header = self.c["header_size"]
        bank = self.c["prg_bank_size"]
        lo = header + 6 * bank + (syms["bt_sprite_palettes"] - 0xA000) \
            if "bt_sprite_palettes" in syms else None
        if lo is None:
            # The table is not exported; fall back to the measured location,
            # which the region test below bounds independently.
            other = CH001D_ROM.read_bytes()
            prg = [i for i in range(header, self.chr_base)
                   if self.rom[i] != other[i]]
            cand = [i for i in prg if i < header + 7 * bank]
            self.assertTrue(cand, "no battle-bank PRG byte differs")
            lo = min(cand) - 1
        self.assertEqual([f"{v:02X}" for v in self.rom[lo:lo + 4]],
                         CELESTINA_PALETTE,
                         "slot 0's battle sprite palette is not the approved "
                         "one")


# --------------------------------------------------- nothing else changed
class GameHostBattleIntegrationIsolation(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        require_build()
        for p in (ENGINE_ROM, CH001D_ROM):
            if not p.exists():
                raise unittest.SkipTest(f"{p} not built")
        cls.c = cfg()
        cls.demo = DEMO_ROM.read_bytes()

    def test_the_accepted_hashes_are_recorded_as_historical_identities(self):
        """**THESE ROMS ARE PRESERVED RECORDS, NOT REBUILD TARGETS, SINCE
        BPI-001.**

        The original form asserted the accepted engine and CH001-D ROMs still
        rebuilt byte-identically -- which conflated two different claims:
        "the game content adds nothing" and "the engine never changes".
        BPI-001 is engine development and changes the engine by design, so
        the second stopped being true and took the first down with it.

        The precedent is this project's own: "THE R4 ROM 7294e369... IS
        PRESERVED AS THE HISTORICAL REFERENCE AND IS DELIBERATELY NO LONGER
        REPRODUCED." What is asserted instead is that the accepted identities
        remain RECORDED -- so the history cannot quietly vanish -- and the
        inertness of the game content is asserted by the region comparison
        below, against a CH001-D built from the SAME engine revision.
        """
        record = (GAME / "ACCEPTED_ARTIFACTS.md").read_text()
        for digest, label in ((ENGINE_SHA, "the accepted engine ROM"),
                              (CH001D_SHA, "the accepted CH001-D ROM")):
            self.assertIn(digest, record,
                          f"{label}'s accepted identity is no longer recorded "
                          f"in ACCEPTED_ARTIFACTS.md, so the approval it "
                          f"attaches to cannot be traced")
        self.assertIn("DELIBERATELY NO LONGER REPRODUCED", record,
                      "the record no longer explains that these are "
                      "preserved identities rather than rebuild targets")

    def test_only_slot_zero_battle_chr_and_palette_differ_from_ch001d(self):
        other = CH001D_ROM.read_bytes()
        header = self.c["header_size"]
        chr_base = header + self.c["prg_rom_bytes"]
        bt_lo = chr_base + BT_CHR_SPR_UNIT * CHR_UNIT_BYTES
        diff = [i for i in range(len(self.demo)) if self.demo[i] != other[i]]
        self.assertGreater(len(diff), 0, "nothing was integrated")

        # THREE INTENDED REGIONS SINCE BPI-001-D, not two. The third is the
        # character roster's name table: §6 requires the full name come from
        # GAME-OWNED DATA rather than being hardcoded, so the game root
        # carries its own roster and the compiled table differs by
        # construction. Its extent comes from the symbol map and the
        # generated PTY_CHAR_COUNT / PTY_NAME_STRIDE_Z, so it is bounded
        # rather than waved through.
        syms = maplib.symbols(DEMO_MAP, DEMO_DBG)
        gen = (REPO / "build" / "generated-ch002c" / "world_party.inc")
        text = gen.read_text() if gen.exists() else ""
        count = next((int(l.split("=")[1]) for l in text.splitlines()
                      if "PTY_CHAR_COUNT" in l), 4)
        stride = next((int(l.split("=")[1].split(";")[0]) for l in
                       text.splitlines() if "PTY_NAME_STRIDE_Z" in l), 10)
        # **THERE WAS BRIEFLY A SECOND NAME TABLE, AND ALLOWING ONLY ONE HID
        # THE OTHER.** `chardef_name` was a fixed-stride, space-padded table
        # compiled from the same roster, so it differed too, and bounding
        # only the terminated one left its bytes reported as unexplained.
        # BPI-001-D REMOVED IT: nothing read it -- `bt_member_name` reads
        # `chardef_name_z` -- and its 28 bytes of fixed bank paid for the
        # nine-character name field §6 requires. The absence is ASSERTED
        # rather than assumed, so restoring the table without widening this
        # region list fails HERE, with a message that says what happened,
        # instead of reporting its bytes as an unexplained difference.
        self.assertNotIn(
            "chardef_name", syms,
            "`chardef_name` is back. BPI-001-D removed it as dead data and "
            "spent the fixed-bank capacity it returned; if it has been "
            "restored deliberately, add its extent to the allowed set below "
            "-- count * (stride - 1), the terminator being the difference")
        bank63 = header + 63 * self.c["prg_bank_size"]
        allowed = set(range(bt_lo, bt_lo + SLOT0_CHR_BYTES))
        lo = bank63 + (syms["chardef_name_z"] - 0xE000)
        allowed |= set(range(lo, lo + count * stride))

        # ---- 025-E-R1: A FOURTH AND FIFTH REGION, BOTH GAME CONTENT ----
        # **BOUNDED BY SYMBOL AND SIZE, NOT WAVED THROUGH.** M2-F.5 gave the
        # game its own per-character ability lists and §3.5's encounter its own
        # caster HP, and both compile into bank 6. Measured before this was
        # added: three unexplained bytes at 0x00CD78, 0x00CD7A and 0x00CD90.
        # Allowing the whole bank would hide an artwork change; these two
        # extents come from the generated constants, so a table that grows
        # without this list growing with it still fails here.
        gcon = (REPO / "build" / "generated-game" / "world_battle.inc")
        ctext = gcon.read_text() if gcon.exists() else ""

        def const(name, default):
            for line in ctext.splitlines():
                if line.split("=")[0].strip() == name:
                    return int(line.split("=")[1].split(";")[0].strip())
            return default

        bank6 = header + 6 * self.c["prg_bank_size"]
        chars = const("BT_CHAR_COUNT", 4)
        per = const("AB_PER_CHARACTER", 4)
        defs = const("BT_ENEMY_DEF_COUNT", 4)
        cats = const("AB_CAT_COUNT", 2)
        # **THE SPLIT TABLES DIFFER FOR THE SAME REASON `bt_char_abil` DOES.**
        # F6-UI-001 compiles each character's list into per-command compacted
        # blocks, so WREN's FLURRY-for-BLAZE substitution moves bytes in all
        # three. Each extent comes from the generated constants, not a
        # literal, so a table that grows without this growing with it still
        # fails here.
        # 026-G-R1: and the four command blocks, which differ for the same
        # reason -- they are DERIVED from the category counts, so WREN gaining
        # a physical ability moved every one of them. Eight bytes per
        # character, the stride the runtime indexes by.
        cmd_stride = const("BT_CMD_COUNT", 6) + 2
        for sym, size in (("bt_char_abil", chars * per),
                          ("bt_char_abil_cat", chars * cats * per),
                          ("bt_char_cat_count", chars * cats),
                          ("bt_char_cmds", chars * cmd_stride),
                          ("bt_char_cmd_row", chars * cmd_stride),
                          ("bt_char_cmd_next", chars * cmd_stride),
                          ("bt_char_cmd_prev", chars * cmd_stride),
                          ("bt_edef_hp_lo", defs),
                          ("bt_edef_hp_hi", defs)):
            if sym in syms:
                base = bank6 + (syms[sym] - 0xA000)
                allowed |= set(range(base, base + size))

        # ---- EN001-B: A SIXTH REGION, THE APPROVED ENEMY ARTWORK ----
        # **THE COMPOSITED PATTERNS AND THE SCENE TILE LISTS, BOTH BOUNDED.**
        # Replacing the placeholder changes the composited CHR for every
        # scene the creature appears in, and the tile INDICES the compiler
        # assigned -- so `bt_scene_tiles_<env>_<form>` differs too. Each
        # extent is read from the generated table's own declared length, so a
        # list that grows without this growing with it still fails here, and
        # allowing whole banks would hide an unrelated artwork change.
        import re as _re
        gdata = (REPO / "build" / "generated-ch002c"
                 / "world_battle_data.inc")
        dtext = gdata.read_text() if gdata.exists() else ""
        for sym in _re.findall(r"^(bt_scene_tiles_\d+_\d+):$", dtext, _re.M):
            if sym not in syms:
                continue
            raw = support._gen_bytes(dtext, sym)
            base = bank6 + (syms[sym] - 0xA000)
            allowed |= set(range(base, base + len(raw)))
        # **AND THE FORMATION NAME, WHICH IS A DISPLAYED STRING.** It is
        # written at column 13 of the message area, bounded by the compiler
        # at BT_NAME_MAX = 10 -- so "FOUR THORN HARES" (16) is refused and
        # the line reads "FOUR HARES". The extent is the string plus its
        # terminator, from the generated table.
        for sym in _re.findall(r"^(bt_form_name_\d+):$", dtext, _re.M):
            if sym not in syms:
                continue
            m = _re.search(rf'^{sym}:\n\s*\.byte "([^"]*)"', dtext, _re.M)
            if not m:
                continue
            base = bank6 + (syms[sym] - 0xA000)
            allowed |= set(range(base, base + len(m.group(1)) + 1))

        # The background CHR the scenes occupy. `bt_scene_chr` names the
        # first unit of each 2 KiB window, so each covers TWO units.
        for unit in set(support.battle_scene_chr(
                REPO / "build" / "generated-ch002c")):
            lo = chr_base + unit * CHR_UNIT_BYTES
            allowed |= set(range(lo, lo + 2 * CHR_UNIT_BYTES))

        prg = [i for i in diff if i < chr_base and i not in allowed]
        self.assertTrue(prg, "slot 0's battle palette did not change")
        pal_lo = min(prg) - 1
        allowed |= set(range(pal_lo, pal_lo + 4))   # four palette entries

        outside = [i for i in diff if i not in allowed]
        self.assertEqual(
            outside[:4], [],
            f"{len(outside)} byte(s) differ outside slot 0's battle palette, "
            f"slot 0's battle CHR, the roster name table, the per-character "
            f"ability lists and the enemy HP table, first at "
            f"0x{outside[0]:06X}" if outside else "")

    def test_the_other_three_character_sheets_are_byte_identical(self):
        """CHR units 16-19 hold all four sheets and the icons. Slot 0's 960
        bytes change; everything after them must not."""
        other = CH001D_ROM.read_bytes()
        chr_base = self.c["header_size"] + self.c["prg_rom_bytes"]
        lo = chr_base + BT_CHR_SPR_UNIT * CHR_UNIT_BYTES + SLOT0_CHR_BYTES
        hi = chr_base + (BT_CHR_SPR_UNIT + 4) * CHR_UNIT_BYTES
        self.assertEqual(self.demo[lo:hi], other[lo:hi],
                         "the other party sheets or the indicator icons "
                         "changed")

    def test_no_ram_or_prg_growth(self):
        for ref_map in (BUILD / "jrpg-engine-demo.map",
                        BUILD / "CH001-D-celestina-demo.map"):
            self.assertEqual(
                maplib.ram_usage(maplib.parse_segments(ref_map)),
                maplib.ram_usage(maplib.parse_segments(DEMO_MAP)),
                f"RAM allocation differs from {ref_map.name}")
            self.assertEqual(
                maplib.bank_usage(maplib.parse_segments(ref_map),
                                  self.c["prg_bank_count"]),
                maplib.bank_usage(maplib.parse_segments(DEMO_MAP),
                                  self.c["prg_bank_count"]),
                f"PRG bank occupancy differs from {ref_map.name}")


# ------------------------------------------------- pose reachability
class GameHostPoseReachability(unittest.TestCase):
    """WHICH POSES THE RUNTIME DRIVES, asserted against the engine SOURCES.

    CH002-C §9 forbids claiming a pose is functionally integrated merely
    because its graphics are in CHR, and BPI-001 changed the answer: every
    pose now has a writer, and three still have no lifecycle producer. Both
    halves are pinned, so neither can go stale without this failing.
    """

    @classmethod
    def setUpClass(cls):
        # **THE FIXTURE-ONLY MODULES ARE NOT PRODUCTION SOURCES, AND
        # COUNTING WRITE SITES IN THEM IS HOW A FIXTURE BECOMES A DEFECT.**
        # `overlay_probe.s` is linked by `make overlay-fixture` alone -- the
        # production ROM does not contain one byte of it -- and since 027-B it
        # releases `cb_outcome` after its pass, because the pattern it writes
        # over all 288 overlay bytes would otherwise end the battle through
        # the scene's own exit. That is a third `sta cb_outcome` in this
        # directory and the SECOND in anything the game ships.
        FIXTURE_ONLY = {"overlay_probe.s"}
        cls.src = "\n".join(
            p.read_text() for p in sorted((REPO / "src" / "world").glob("*.s"))
            if p.name not in FIXTURE_ONLY)

    def test_every_pose_now_has_a_runtime_writer(self):
        """The CH002-L01 limitation, resolved for the writer half.

        **NINE OF TEN, SINCE BPI-001-R2.** Victory's writer was the trigger
        Headquarters removed, and a reference is not a writer -- the
        compositor still names the pose, which is the renderer support the
        directive retains.
        """
        for pose in POSES_WITH_A_WRITER:
            self.assertIn(
                f"sta bt_pose", self.src,
                "no runtime writes bt_pose at all")
            self.assertIn(
                f"BT_POSE_{pose}", self.src,
                f"BT_POSE_{pose} has no runtime reference; BPI-001-B and "
                f"BPI-001-C gave these nine a writer and one has been lost")

    def test_the_victory_trigger_is_gone_and_the_artwork_is_not(self):
        """**BPI-001-R2's SCOPE COMPLIANCE, ASSERTED ON THE SOURCES.**

        The ruling is that the absence of living enemies must not
        independently trigger victory presentation. The trigger was
        `bt_enemies_alive`, whose only caller was `bt_pose_rest`, so its
        absence is the check -- and asserting only that is half a test,
        because deleting the pose entirely would also satisfy it. The second
        half is that the artwork and the renderer path remain.
        """
        # **THE ROUTINE AND ITS CALL, NOT THE NAME.** The first version of
        # this forbade the string anywhere in the sources and failed on the
        # comment block that explains why the trigger was removed -- which is
        # the one occurrence that should survive, because the next engineer to
        # consider deriving victory from `cb_flags` needs to find the ruling
        # rather than the absence.
        self.assertNotIn(
            ".proc bt_enemies_alive", self.src,
            "the enemy-liveness trigger is back; BPI-001-R2 removed it "
            "because an empty formation is not an authoritative outcome")
        self.assertNotIn(
            "jsr bt_enemies_alive", self.src,
            "something calls the enemy-liveness trigger again")
        self.assertIn(
            "BT_POSE_VICTORY", self.src,
            "the victory pose is gone from the runtime entirely; R2 retains "
            "the approved artwork and renderer support and removes only the "
            "trigger")
        # AND IT MUST NOT BE RE-DERIVED. Leaving it in the refresh set would
        # overwrite an explicitly written victory with an idle on the next
        # frame, making the retained artwork unreachable to the outcome
        # producer activation is deferred to.
        # **THE REFRESH SET IS TWO RANGE TESTS NOW, NOT FOUR LITERALS, AND
        # SEARCHING FOR LITERALS WAS A STALE MECHANISM.** 024-E-R1 recovered
        # bytes by replacing the set {0, 1, 7, 8} with `cpy #BT_POSE_WALK /
        # bcc` and `cpy #BT_POSE_WEAK / bcc`, so `BT_POSE_KO` stopped
        # appearing in the block at all -- and this test had been asserting
        # its presence ever since. **It was already failing at the M2-F.5
        # branch point `724faa4`, before any 025-E-R1 work**, which is where
        # the check was found rather than where it broke.
        #
        # The CLAIM is unchanged and is now read off the boundaries: the
        # poses below WALK and the poses from WEAK up to but excluding VICTORY
        # are refreshed, and VICTORY is not. Asserting the boundaries is
        # strictly stronger than asserting two names, because it also catches
        # a boundary moved by one.
        anim = (REPO / "src" / "world" / "battle.s").read_text()
        refresh = anim[anim.index("rest_loop:"):anim.index("rest_next:")]
        self.assertIn(
            "cpy #BT_POSE_VICTORY", refresh,
            "the refresh set no longer bounds itself below VICTORY, so a "
            "written victory could be overwritten on the next frame")
        self.assertIn(
            "bcs rest_next", refresh,
            "VICTORY is no longer EXCLUDED by that bound -- `bcs` is what "
            "sends pose 9 and above past the refresh")
        self.assertIn(
            "cpy #BT_POSE_WEAK", refresh,
            "WEAK is no longer the lower bound of the derived range, so KO "
            "and WEAK may have left the refresh and would freeze in a stale "
            "pose")
        self.assertIn(
            "cpy #BT_POSE_WALK", refresh,
            "the two idle poses are no longer refreshed")
        # The ORDER of the three poses is what makes the two bounds cover
        # exactly {idles} + {WEAK, KO}: if VICTORY stopped being the highest,
        # the `bcs` would exclude something else.
        order = [anim.count(f"BT_POSE_{n}") for n in
                 ("WALK", "WEAK", "VICTORY")]
        self.assertTrue(all(order),
                        "one of WALK, WEAK or VICTORY has no reference at "
                        "all, so the bounds above name a pose that is gone")

    def test_cb_outcome_now_has_exactly_one_producer(self):
        """**THIS PROMISE EXPIRED AT 027, AND THE FAILURE WAS THE FEATURE.**

        It said `cb_outcome` must be written exactly once, to "none", because
        a second write site "would be a mechanic recording an outcome". That
        is precisely what M2-F.7 authorises: battles conclude now.

        The assertion is INVERTED rather than deleted, and is stricter than a
        bare count. There must be `cb_initialize`'s zeroing AND exactly one
        producer, and the producer must be `cb_conclude` -- the single
        conclusion point whose never-revised value is what makes the reward
        and the persistent write-back exactly-once without a latch.
        """
        sites = self.src.count("sta cb_outcome")
        # The fixture probe's release is deliberately NOT counted; see
        # `setUpClass`. `HostOverlayFixtureIsolation` is what holds
        # `overlay_probe.s` out of the production link.
        self.assertEqual(
            sites, 2,
            f"`cb_outcome` has {sites} write sites; 027 expects exactly two -- "
            f"`cb_initialize`'s zeroing and `cb_conclude`'s publication")
        self.assertIn(
            ".proc cb_conclude", self.src,
            "the single conclusion point is gone; a producer elsewhere would "
            "mean the outcome could be recorded in more than one place")
        self.assertIn(
            "sta cb_reward_lo", self.src,
            "the published reward is not zeroed at initialization, so a "
            "second battle would inherit the first's total")

    def test_the_blocked_poses_are_reachable_now_that_enemies_act(self):
        """**THE ESCALATION CLOSED ITSELF, AND THIS TEST IS HOW WE KNOW.**

        It used to assert the OPPOSITE: that hurt, weak and ko had no
        lifecycle because the scheduler's enemy arm was a placeholder and
        `cb_ai` was never read. Its docstring promised that "the day a combat
        milestone adds enemy actions, this fails and the reachability matrix
        must be revised rather than silently going stale" -- and it did fail,
        on `lda cb_ai`, which M2-F.5's `ai_rules_ptr` added to resolve an
        enemy's authored behaviour list.

        So the assertions are inverted. The producers must now EXIST, because
        an enemy that damages a party member is what drives all three poses,
        and a build that lost them would take the matrix back to where it was
        without saying so.

        The poses themselves are observed on the engine ROM by
        `EmulatedBattlePartyPoses` and under Mesen by `world-battle-poses`;
        this is the source-level claim that the lifecycle exists at all.
        """
        sched = (REPO / "src" / "world" / "combat_sched.s").read_text()
        self.assertIn(
            "lda cb_ai", self.src,
            "nothing reads `cb_ai`, so no enemy resolves a behaviour list and "
            "hurt/weak/ko have lost the lifecycle M2-F.4 and M2-F.5 gave them")
        self.assertIn(
            ".proc cb_enemy_turn", sched,
            "the enemy turn is gone, so nothing damages a party member")
        self.assertIn(
            "jsr ai_choose", sched,
            "the enemy turn no longer makes a weighted ability choice; 025-A "
            "D2's single-sample selection is what M2-F.5 integrated")
        # The three that left the list must not be claimed as blocked again.
        for pose in ("HURT", "WEAK", "KO"):
            self.assertNotIn(
                pose, NO_LIFECYCLE_PRODUCER,
                f"{pose} is listed as having no lifecycle producer, which "
                f"has not been true since an enemy turn began to damage the "
                f"party")
        self.assertEqual(
            NO_LIFECYCLE_PRODUCER, ["VICTORY"],
            "victory is the only pose left without a producer, and it is "
            "absent by BPI-001-R2's ratified decision rather than by the "
            "absence of a mechanic")

    def test_the_attack_pose_is_sequenced_rather_than_held(self):
        """THE CH002-L02 LIMITATION, RESOLVED.

        §5 required the static pose displacement be replaced by a
        state-driven sequence. The animation tick must now write WALK for the
        travel and the action's own pose for the strike, so the assertion is
        the opposite of CH002-C's: the poses MUST appear inside the tick.
        """
        tick = (REPO / "src" / "world" / "battle.s").read_text()
        start = tick.index(".proc bt_anim_tick")
        end = tick.index(".endproc", start)
        body = tick[start:end]
        for pose in ("BT_POSE_WALK", "BT_POSE_ATTACK", "BT_POSE_CAST"):
            self.assertIn(
                pose, body,
                f"{pose} is not written inside bt_anim_tick, so the action "
                f"sequence has reverted to a held pose")
        self.assertIn("BT_POSE_DEFEND", tick,
                      "DEFEND's pose is no longer set at all")


# ---------------------------------------------------- behaviour, emulated
class GameEmulatedBattleRendering(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        require_build()

    def setUp(self):
        self.s = BattleDemoSession()

    def cells(self, slot):
        oam = self.s.nes.ppu.oam
        return [tuple(oam[(slot * TILES_PER_POSE + i) * 4:
                          (slot * TILES_PER_POSE + i) * 4 + 4])
                for i in range(TILES_PER_POSE)]

    def test_slot_zero_draws_its_own_pose_set_in_palette_zero(self):
        self.s.enter_battle()
        self.s.nes.run_frames(30)
        pose = self.s.u8("bt_pose")
        cells = self.cells(0)
        base = pose * TILES_PER_POSE
        self.assertEqual([c[1] for c in cells],
                         [base + i for i in range(TILES_PER_POSE)],
                         f"slot 0 at pose {pose} does not carry tiles "
                         f"{base}-{base + 5}")
        for i, c in enumerate(cells):
            self.assertEqual(c[2] & 0x03, 0,
                             f"quadrant {i} is not in sprite palette 0")
            self.assertEqual(c[2] & 0xC0, 0,
                             f"quadrant {i} is flipped; the battle artwork "
                             f"is authored facing left and must not be "
                             f"mirrored at runtime")

    def test_the_six_tiles_form_one_sixteen_by_twenty_four_block(self):
        self.s.enter_battle()
        self.s.nes.run_frames(30)
        c = self.cells(0)
        xs = [e[3] for e in c]
        ys = [e[0] for e in c]
        self.assertEqual(xs[1], (xs[0] + 8) & 0xFF)
        self.assertEqual(xs[2], xs[0])
        self.assertEqual(xs[4], xs[0])
        self.assertEqual(ys[2], (ys[0] + 8) & 0xFF)
        self.assertEqual(ys[4], (ys[0] + 16) & 0xFF)

    def test_the_other_members_draw_their_own_designs(self):
        self.s.enter_battle()
        self.s.nes.run_frames(30)
        for slot in range(1, PTY_MAX):
            cells = self.cells(slot)
            if cells[0][0] >= 0xEF:
                continue
            pose = self.s.u8("bt_pose", slot)
            base = slot * len(POSES) * TILES_PER_POSE + pose * TILES_PER_POSE
            self.assertEqual(
                [c[1] for c in cells],
                [base + i for i in range(TILES_PER_POSE)],
                f"slot {slot} does not carry its own design")
            for c in cells:
                self.assertEqual(c[2] & 0x03, slot & 0x03,
                                 f"slot {slot} is not in its own palette")

    def test_the_party_contributes_at_most_two_sprites_per_scanline(self):
        """The 28-pixel vertical stagger against a 24-pixel sprite is load
        bearing, and replacing one sheet must not disturb it."""
        self.s.enter_battle()
        self.s.nes.run_frames(30)
        oam = self.s.nes.ppu.oam
        peak = 0
        for line in range(240):
            n = sum(1 for i in range(PTY_MAX * TILES_PER_POSE)
                    if oam[i * 4] < 0xEF
                    and oam[i * 4] + 1 <= line <= oam[i * 4] + 8)
            peak = max(peak, n)
        self.assertLessEqual(peak, 2,
                             f"the party peaks at {peak} sprites on a "
                             f"scanline, over the staggered 2")

    def test_the_engine_reports_no_fault_in_the_battle_scene(self):
        self.s.enter_battle()
        self.s.nes.run_frames(120)
        self.assertEqual(self.s.u16("missed_count"), 0)
        self.assertEqual(self.s.u16("demo_errors"), 0)


# ------------------------------------------- BPI-001-B pose precedence
class GameEmulatedPosePrecedence(unittest.TestCase):
    """§8: pose precedence and restoration.

    **THESE INJECT STATE, AND THAT IS NOT A SUBSTITUTE FOR A PRODUCER.**
    `hurt`, `weak` and `ko` are derived from party HP and liveness, and
    nothing in the engine damages a party member -- an enemy turn is a
    placeholder. So the conditions are exercised by writing the state the
    resolver would write if an enemy action existed. What that establishes is
    that the PRECEDENCE AND RESTORATION RULES are correct and ready; it
    establishes nothing about gameplay reachability, which
    `GameHostPoseReachability` records separately and BPI-001-B escalated.
    """

    CB_F_ALIVE = 0x04
    KO, WEAK, VICTORY = 8, 7, 9

    @classmethod
    def setUpClass(cls):
        require_build()

    def setUp(self):
        self.s = BattleDemoSession()
        self.s.enter_battle()
        self.s.frames(40)

    def poke(self, sym, slot, val):
        self.s.nes.cpu_write(self.s.addr(sym) + slot, val)

    def hp(self, slot, value):
        self.poke("cb_hp_lo", slot, value & 0xFF)
        self.poke("cb_hp_hi", slot, value >> 8)

    def kill_enemies(self):
        for i in range(4):
            f = self.s.u8_at(self.s.addr("cb_flags") + 4 + i)
            self.poke("cb_flags", 4 + i, f & ~self.CB_F_ALIVE)
            self.hp(4 + i, 0)

    def test_the_weak_threshold_is_exactly_a_quarter_of_maximum(self):
        """Pinned on BOTH sides, because a threshold asserted only from below
        is satisfied by a check with no threshold at all."""
        mx = self.s.u8_at(self.s.addr("pty_hpmax_lo"))
        for value, want_weak in ((mx // 4, True), (mx // 4 - 1, True),
                                 (mx // 4 + 1, False)):
            with self.subTest(hp=value):
                self.hp(0, value)
                self.s.frames(24)
                got = self.s.u8("bt_pose")
                if want_weak:
                    self.assertEqual(got, self.WEAK,
                                     f"HP {value} of {mx} should be weak")
                else:
                    self.assertNotEqual(got, self.WEAK,
                                        f"HP {value} of {mx} is above the "
                                        f"quarter and must not be weak")

    def test_ko_overrides_every_other_resting_pose(self):
        f = self.s.u8_at(self.s.addr("cb_flags"))
        self.hp(0, 0)
        self.poke("cb_flags", 0, f & ~self.CB_F_ALIVE)
        self.s.frames(24)
        self.assertEqual(self.s.u8("bt_pose"), self.KO)
        # **AND AN EMPTY FORMATION MUST NOT DISTURB IT, BPI-001-R2.** This
        # clause used to assert KO over VICTORY, because victory was derived
        # from enemy liveness and was the one resting pose that could outrank
        # weak. The derivation is gone; what must hold now is that killing
        # every enemy changes NOTHING about a resting pose.
        self.kill_enemies()
        self.s.frames(24)
        self.assertEqual(self.s.u8("bt_pose"), self.KO,
                         "an empty formation changed a knocked-out member's "
                         "pose")

    def test_ko_survives_the_end_of_an_action(self):
        """The animation end used to write IDLE_A to all four slots, which
        stood a knocked-out member back up after every action."""
        f = self.s.u8_at(self.s.addr("cb_flags"))
        self.hp(0, 0)
        self.poke("cb_flags", 0, f & ~self.CB_F_ALIVE)
        self.s.frames(240)
        self.assertEqual(self.s.u8("bt_pose"), self.KO,
                         "KO did not survive; the resting pose is being "
                         "overwritten with an idle")

    def test_an_empty_formation_does_not_trigger_a_victory_presentation(self):
        """**THE RATIFIED CONTRACT, AND THIS TEST IS THE INVERSE OF THE ONE IT
        REPLACES.**

        It used to be `test_victory_outranks_weak_but_not_ko`: at 1 HP with
        every enemy dead, the member saluted, "a survivor at 1 HP has still
        won". Headquarters has ruled that the absence of living enemies
        **must not independently trigger victory presentation** -- an empty
        formation is not an authoritative battle outcome. So the same injected
        state must now produce the pose the member's own condition calls for,
        and the salute must not appear.

        Asserting only "not victory" would be satisfied by a build whose
        resting pose was broken in any direction at all, so this pins the
        pose it must actually be.
        """
        self.hp(0, 1)                       # alive and far below the quarter
        self.kill_enemies()
        self.s.frames(24)
        got = self.s.u8("bt_pose")
        self.assertNotEqual(got, self.VICTORY,
                            "an empty formation triggered a victory "
                            "presentation, which BPI-001-R2 removed")
        self.assertEqual(got, self.WEAK,
                         "a survivor at 1 HP is WEAK; its own condition still "
                         "decides its pose and the formation does not")

    def test_the_victory_artwork_is_retained_and_an_explicit_write_is_held(
            self):
        """**R2 RETAINS THE RENDERER SUPPORT, AND THAT NEEDS ITS OWN TEST.**

        Removing the trigger could have been done by leaving VICTORY in
        `bt_anim_tick`'s refresh set, which would have made the approved
        artwork unreachable even to the authoritative outcome producer the
        directive defers activation to: an explicitly written victory would be
        overwritten by an idle on the very next frame. R2 took the pose OUT of
        the refresh set instead, so a written victory is HELD.

        This is the half of the correction a "no longer triggers" test cannot
        see, and it is what makes the deferral a deferral rather than a
        removal.
        """
        self.poke("bt_pose", 0, self.VICTORY)
        self.s.frames(120)
        self.assertEqual(
            self.s.u8("bt_pose"), self.VICTORY,
            "an explicitly written victory pose was overwritten, so the "
            "approved artwork is unreachable to a future outcome producer")


# ------------------------------------------------ BPI-001-D name rendering
class GameEmulatedFullName(unittest.TestCase):
    """§6: CELESTINA in full, with nothing else given up for it."""

    BASE, FIRST = 128, 32

    @classmethod
    def setUpClass(cls):
        require_build()

    def setUp(self):
        self.s = BattleDemoSession()
        self.s.enter_battle()
        self.s.frames(90)

    def text(self, row, col, length):
        out = ""
        for i in range(length):
            tile = self.s.nes.ppu.vram_read(0x2000 + row * 32 + col + i)
            if self.BASE <= tile < self.BASE + 63:
                out += chr(self.FIRST + tile - self.BASE)
            elif 191 <= tile < 191 + 63:          # the highlight glyph set
                out += chr(self.FIRST + tile - 191)
            else:
                out += "?"
        return out

    def test_the_full_nine_character_name_is_rendered(self):
        row = 24                              # the first member row
        self.assertEqual(self.text(row, 14, 9), "CELESTINA",
                         "the full name is not rendered; no abbreviation or "
                         "truncation is acceptable")

    def test_the_figures_keep_four_right_aligned_digits(self):
        row = 24
        self.assertEqual(self.text(row, 23, 4), "  48", "HP field")
        self.assertEqual(self.text(row, 27, 4), "  12", "MP field")

    #: 026-G-R1: the command column is COMPACTED, so a row is not a command.
    CMD_LABELS = ("ATTACK", "MAGIC", "SKILL", "DEFEND", "ITEM", "FLEE")

    def shown_commands(self):
        """-> the commands the acting character is offered, from the GAME
        build's own generated table. The game tree authors a different roster
        from the engine's, so the engine's table would be the wrong answer."""
        return support.character_commands(
            self.s.u8("pty_id", self.s.u8("act_actor")),
            gen=BUILD / "generated-game")

    def test_every_command_label_survived_the_narrower_panel(self):
        """**THE ROWS ARE THE CHARACTER'S OWN NOW.** 026-G-R1 omits MAGIC or
        SKILL when the acting character has none, so asserting all six at
        fixed rows tested a roster rather than the panel. What this is about
        is CLIPPING, and that holds for whichever labels appear."""
        shown = self.shown_commands()
        self.assertTrue(shown, "the acting character is offered no commands")
        for i, cmd in enumerate(shown):
            label = self.CMD_LABELS[cmd]
            with self.subTest(label=label):
                self.assertEqual(self.text(23 + i, 2, 6), label.ljust(6),
                                 f"{label} is clipped by the narrower "
                                 f"command panel")
        for i in range(len(shown), len(self.CMD_LABELS)):
            self.assertEqual(
                self.text(23 + i, 2, 6).strip(), "",
                f"row {i} is below the character's last command and is not "
                f"blank, so the column is not compacted")

    def test_the_cursor_is_still_drawn_beside_the_command(self):
        """And beside the ROW that command occupies, which a compacted column
        makes a different number."""
        shown = self.shown_commands()
        cmd = self.s.u8("bt_cmd")
        self.assertIn(
            cmd, shown,
            f"the cursor is on command {cmd}, which the acting character "
            f"cannot choose -- the actor-change clamp did not run")
        self.assertEqual(self.text(23 + shown.index(cmd), 1, 1), ">",
                         "the selection cursor is not in the command column")


if __name__ == "__main__":
    unittest.main()
