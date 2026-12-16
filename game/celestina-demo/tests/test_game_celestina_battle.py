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

#: The five poses with no `sta bt_pose` anywhere in the accepted engine.
#: Asserted against the SOURCES, so the day a milestone wires one up this
#: fails and the reachability matrix has to be revised rather than quietly
#: going stale.
NO_RUNTIME_WRITER = ["WALK", "HURT", "WEAK", "KO", "VICTORY"]
HAS_RUNTIME_WRITER = ["IDLE_A", "IDLE_B", "ATTACK", "CAST", "DEFEND"]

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

    def test_only_slot_zero_changed_in_the_battle_configuration(self):
        """The game config is the engine's with TWO edits. Everything else --
        every environment, enemy, formation, the party geometry, the icon
        palette -- must be identical, or 'preserve the remaining resources'
        is an assurance rather than a fact."""
        engine = json.loads(
            (REPO / "assets" / "world" / "battle" / "battle.json").read_text())
        game = json.loads((BATTLE / "battle.json").read_text())
        differing = sorted(k for k in set(engine) | set(game)
                           if engine.get(k) != game.get(k))
        self.assertEqual(differing, ["character_sheets", "sprite_palettes"],
                         f"the game battle config differs from the engine's "
                         f"in {differing}, expected only the two slot-0 keys")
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
        artwork the engine does not ship."""
        for name in ("chars_sable.battlesprites", "chars_briar.battlesprites",
                     "chars_wren.battlesprites", "field.battletiles",
                     "field_cavern.battlefield", "field_meadow.battlefield",
                     "icons.battlesprites"):
            link = BATTLE / name
            self.assertTrue(link.is_symlink(), f"{name} must be a symlink")
            self.assertEqual(
                link.resolve(),
                (REPO / "assets" / "world" / "battle" / name).resolve())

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
        other = CH001D_ROM.read_bytes()
        header = self.c["header_size"]
        prg = [i for i in range(header, self.chr_base)
               if self.rom[i] != other[i]]
        self.assertEqual(len(prg), 3,
                         f"{len(prg)} PRG bytes differ from CH001-D, "
                         f"expected exactly the three palette entries")
        lo = min(prg) - 1
        self.assertEqual([f"{v:02X}" for v in self.rom[lo:lo + 4]],
                         CELESTINA_PALETTE)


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

    def test_the_reference_roms_still_have_their_accepted_hashes(self):
        self.assertEqual(sha(ENGINE_ROM), ENGINE_SHA,
                         "the accepted engine ROM no longer reproduces")
        self.assertEqual(sha(CH001D_ROM), CH001D_SHA,
                         "the accepted CH001-D ROM no longer reproduces")

    def test_only_slot_zero_battle_chr_and_palette_differ_from_ch001d(self):
        other = CH001D_ROM.read_bytes()
        header = self.c["header_size"]
        chr_base = header + self.c["prg_rom_bytes"]
        bt_lo = chr_base + BT_CHR_SPR_UNIT * CHR_UNIT_BYTES
        diff = [i for i in range(len(self.demo)) if self.demo[i] != other[i]]
        self.assertGreater(len(diff), 0, "nothing was integrated")
        prg = [i for i in diff if i < chr_base]
        self.assertEqual(len(prg), 3)
        allowed = set(range(min(prg) - 1, min(prg) + 3)) \
            | set(range(bt_lo, bt_lo + SLOT0_CHR_BYTES))
        outside = [i for i in diff if i not in allowed]
        self.assertEqual(
            outside[:4], [],
            f"{len(outside)} byte(s) differ outside slot 0's battle palette "
            f"and CHR, first at 0x{outside[0]:06X}" if outside else "")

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

    CH002-C section 9 forbids claiming a pose is functionally integrated
    merely because its graphics are in CHR. Five of the ten have no
    `sta bt_pose` writer at all, and pinning that here means the day a
    milestone wires one up, this test fails and the reachability matrix in
    the report has to be revised rather than silently going stale.
    """

    @classmethod
    def setUpClass(cls):
        cls.src = "\n".join(
            p.read_text() for p in sorted((REPO / "src" / "world").glob("*.s")))

    def test_five_poses_have_no_runtime_writer(self):
        for pose in NO_RUNTIME_WRITER:
            self.assertNotIn(
                f"BT_POSE_{pose}", self.src,
                f"BT_POSE_{pose} now appears in the runtime. A pose that "
                f"something sets is no longer 'present but not integrated' -- "
                f"revise the CH002-C reachability matrix and move it into the "
                f"authentic qualification.")

    def test_five_poses_do_have_a_runtime_writer(self):
        """The other half of the claim. Without it the test above would pass
        on a build where the renderer had been deleted entirely."""
        for pose in HAS_RUNTIME_WRITER:
            self.assertIn(f"BT_POSE_{pose}", self.src,
                          f"BT_POSE_{pose} has no runtime reference, so the "
                          f"reachable set has shrunk")

    def test_the_attack_pose_is_set_once_and_not_animated(self):
        """Section 9: 'If the current scheduler holds the attack pose
        throughout positional movement, document that behavior. Do not
        silently substitute an improved animation system.' This pins that the
        animation tick still contains no pose advance, so the documented
        limitation cannot quietly stop being true."""
        tick = (REPO / "src" / "world" / "battle.s").read_text()
        start = tick.index(".proc bt_anim_tick")
        end = tick.index(".endproc", start)
        body = tick[start:end]
        for pose in ("BT_POSE_ATTACK", "BT_POSE_CAST", "BT_POSE_WALK"):
            self.assertNotIn(
                pose, body,
                f"{pose} is now written inside bt_anim_tick, so the "
                f"attack-held-throughout-movement limitation has changed")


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


if __name__ == "__main__":
    unittest.main()
