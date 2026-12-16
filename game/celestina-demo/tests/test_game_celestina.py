"""Game-content qualification for CH001-D: Celestina in the accepted engine.

**THESE TESTS ARE GAME-OWNED AND ARE NOT PART OF THE ENGINE'S GATE
INVENTORY.** `tools/gate_runner.py` reconciles the engine's inventory as set
algebra in which an unexpected identifier is fatal, so adding game tests to
`tests/` would make every gate run report a discrepancy. They live here, run
from here, and import the engine's own `tests/support.py` so the emulator,
the session boot sequence and the readiness definition are the engine's and
not a second copy.

    python3 -m unittest discover -s game/celestina-demo/tests \
        -t game/celestina-demo/tests -v

Three classes, matching the engine's own convention so a reader knows what
kind of claim each makes:

  GameHost*      -- the built artifacts are well formed
  GameEmulated*  -- the ROM behaves correctly under the project's emulator

The Mesen qualification is a third kind again and lives in
`qualify_world_sprites.lua`, run against this ROM by `build.sh`.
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
from nesemu.nes import (BUTTON_UP, BUTTON_DOWN,          # noqa: E402
                        BUTTON_LEFT, BUTTON_RIGHT)

BUILD = REPO / "build"

#: THE ARTIFACT AND RESOURCE ROOT UNDER TEST, OVERRIDABLE BY ENVIRONMENT.
#: The negative-control driver builds a deliberately broken artifact under a
#: scratch name from a mutated copy of the resource root and then runs THESE
#: oracles against it. Without the override it would have to keep its own
#: copy of every assertion, which is the second-copy defect this project has
#: now found five times. Unset, both resolve to the real deliverable.
DEMO_NAME = os.environ.get("CH001D_ROM_NAME", "CH001-D-celestina-demo")
RESOURCES = pathlib.Path(os.environ.get("CH001D_RESOURCE_ROOT",
                                        GAME / "resources"))

DEMO_ROM = BUILD / f"{DEMO_NAME}.nes"
DEMO_MAP = BUILD / f"{DEMO_NAME}.map"
DEMO_DBG = BUILD / f"{DEMO_NAME}.dbg"
DEMO_MANIFEST = BUILD / f"{DEMO_NAME}-manifest.json"
SPRITES = RESOURCES / "sprites"

#: The accepted engine baseline. Identified in work package A and recorded
#: here as a LITERAL, so that a change to the engine that alters the shipped
#: ROM fails this suite loudly rather than being absorbed silently into a
#: game build.
BASELINE_ROM = BUILD / "jrpg-engine-demo.nes"
BASELINE_SHA = ("9484ba8f5269389e9103ba91acb4d2e61dff08b1fdeace9adc"
                "d5119a1aeb7e65")

#: The approved artwork archive, COMMITTED under the game tree. It is
#: committed because three committed tools take it as input and its
#: non-engine contents -- the twelve frame PNGs, the atlas, the previews, the
#: native CHR -- exist nowhere else in the repository. It is never modified;
#: what the build consumes is a verified COPY of two of its members.
ARCHIVE = GAME / "artwork" / "CH001-C-R3-production.zip"
ARCHIVE_SHA = ("38a4da3cca22d325d5112a508f12a28e133b7d0646dea29f1"
               "59edad8feeb396a")

#: The mandatory frame order, from CH001-D section 6, as (name, first tile).
MANDATORY_FRAMES = [
    ("down_stand", 0), ("down_step_a", 4), ("down_step_b", 8),
    ("up_stand", 12), ("up_step_a", 16), ("up_step_b", 20),
    ("left_stand", 24), ("left_step_a", 28), ("left_step_b", 32),
    ("right_stand", 36), ("right_step_a", 40), ("right_step_b", 44),
]

#: Digests of the two members the resource root copies, so "a copy and
#: nothing else" is a checkable claim rather than an assurance.
APPROVED_SPRITES_SHA = ("a869b1acdee6b301f286f59f63ad1a36ab6031fa59a04328"
                        "39466f381f475319")
APPROVED_CHR_SHA = ("eb00c096c4cc351b92dc8b0194e01526e172b46f52bf65410"
                    "59d0934a3dd39ca")
APPROVED_PALETTE = [0x0F, 0x22, 0x0C, 0x37]
APPROVED_CHR_BYTES = 768

CHR_UNIT_BYTES = 1024
PLAYER_CHR_UNIT = 4
SPRITE_FRAMES = 12
SPRITE_TILES = 4

DIR_DOWN, DIR_UP, DIR_LEFT, DIR_RIGHT = 0, 1, 2, 3
POSE_STAND, POSE_A, POSE_B = 0, 1, 2
SPRITE_POSES = 3


def require_demo_build():
    missing = [str(p) for p in (DEMO_ROM, DEMO_MAP, DEMO_DBG) if not p.exists()]
    if missing:
        raise unittest.SkipTest(
            "run game/celestina-demo/build.sh first; missing: "
            + ", ".join(missing))


class CelestinaSession(support.WorldSession):
    """The CH001-D demonstration ROM, booted by the ENGINE's own sequence.

    ARTIFACTS and REQUIRE are overridden rather than the constructor, which
    is the pattern `AxisSession` and `CapacitySession` established: one boot
    sequence and one readiness definition for every build of the production
    engine, so a game build cannot drift onto a different definition of
    "ready".
    """
    ARTIFACTS = staticmethod(lambda: (DEMO_ROM, DEMO_MAP, DEMO_DBG))
    REQUIRE = staticmethod(lambda: require_demo_build())


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def player_chr(rom_bytes, cfg):
    lo = cfg["header_size"] + cfg["prg_rom_bytes"] \
        + PLAYER_CHR_UNIT * CHR_UNIT_BYTES
    return rom_bytes[lo:lo + CHR_UNIT_BYTES]


def engine_config():
    return json.loads((REPO / "config" / "engine-demo.json").read_text())


# ------------------------------------------------------------- provenance
class GameHostApprovedArtworkProvenance(unittest.TestCase):
    """The artwork the build consumes is the artwork the Executive approved.

    CH001-D section 7 requires the original archive stay unmodified and that
    any integration-specific adaptation be documented. The adaptation here is
    a FILE COPY and nothing else, and that is exactly what a digest can prove.
    """

    def test_the_committed_archive_is_the_approved_one_and_is_complete(self):
        """The archive is committed because three tools take it as input and
        its non-engine contents exist nowhere else in the repository. A
        committed binary nothing checks is a liability, so its identity is
        pinned here and its membership asserted rather than assumed."""
        self.assertTrue(ARCHIVE.exists(),
                        f"{ARCHIVE} is missing, so verify_ch001_artwork.py, "
                        f"compare_rom.py and make_review_package.py have no "
                        f"input")
        self.assertEqual(sha(ARCHIVE), ARCHIVE_SHA,
                         "the committed archive is not the approved "
                         "CH001-C-R3 artwork")
        with zipfile.ZipFile(ARCHIVE) as z:
            names = set(z.namelist())
        expected = {"CH001-C-R3-manifest.json", "CH001-C-R3.chr",
                    "CH001-C-R3-atlas.png", "README.txt",
                    "sprites/celestina.json", "sprites/celestina.sprites"}
        expected |= {f"frames/{f}.png" for f, _ in MANDATORY_FRAMES}
        missing = sorted(expected - names)
        self.assertEqual(missing, [],
                         f"the committed archive is missing {missing}")

    def test_the_resource_root_copy_equals_the_archive_member(self):
        """The resource root holds a COPY. Comparing it against the archive
        member itself, rather than only against a recorded digest, is what
        makes 'a file copy and nothing else' checkable from the repository
        alone."""
        with zipfile.ZipFile(ARCHIVE) as z:
            for name in ("celestina.json", "celestina.sprites"):
                self.assertEqual(
                    z.read(f"sprites/{name}"),
                    (SPRITES / name).read_bytes(),
                    f"{name} in the resource root differs from the archive "
                    f"member it was copied from")

    def test_the_resource_root_holds_the_approved_indexed_source_unmodified(self):
        self.assertEqual(
            sha(SPRITES / "celestina.sprites"), APPROVED_SPRITES_SHA,
            "the indexed sprite source in the game resource root is not "
            "byte-identical to the approved CH001-C Revision 3 artwork")

    def test_the_sprite_set_declares_the_approved_palette_and_chr_unit(self):
        ss = json.loads((SPRITES / "celestina.json").read_text())
        self.assertEqual([int(c, 16) for c in ss["palette"]],
                         APPROVED_PALETTE)
        self.assertEqual(ss["chr_unit"], PLAYER_CHR_UNIT)
        self.assertEqual(ss["facings"], ["down", "up", "left", "right"])
        self.assertEqual(ss["poses"], ["stand", "step_a", "step_b"])
        self.assertEqual(ss["sheet"], "sprites/celestina.sprites")

    def test_exactly_one_sprite_set_is_bound(self):
        """The asset compiler takes exactly one sprite set per resource root
        and the PLAYER is whichever one it finds. A second file would make
        which artwork ships depend on sort order."""
        found = sorted(p.name for p in SPRITES.glob("*.json"))
        self.assertEqual(found, ["celestina.json"],
                         "the resource root must bind exactly one sprite "
                         "set, and it must be Celestina's")

    def test_the_game_root_reuses_the_engine_demonstration_content(self):
        """Every resource other than the sprite set is the engine's own
        demonstration content, reached by symlink, so a game build cannot
        drift onto maps or artwork the engine does not ship -- the reason the
        engine's own fixture trees are built the same way."""
        for name in ("maps", "tiles", "tilesets", "characters", "battle"):
            link = RESOURCES / name
            self.assertTrue(link.is_symlink(),
                            f"{name} must be a symlink into the engine's "
                            f"resource tree, not a copy")
            self.assertEqual(link.resolve(),
                             (REPO / "assets" / "world" / name).resolve())


# ------------------------------------------------------------ the artifact
class GameHostDemonstrationRom(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        require_demo_build()
        cls.cfg = engine_config()
        cls.rom = DEMO_ROM.read_bytes()

    def test_the_header_and_mapper_are_the_engine_contract(self):
        self.assertEqual(self.rom[:4], b"NES\x1a")
        # NES 2.0 identification: bits 3-2 of byte 7 are 0b10.
        self.assertEqual((self.rom[7] >> 2) & 0x03, 0x02,
                         "the header is not NES 2.0")
        mapper = ((self.rom[6] >> 4) | (self.rom[7] & 0xF0)
                  | ((self.rom[8] & 0x0F) << 8))
        self.assertEqual(mapper, self.cfg["mapper"])

    def test_the_rom_capacity_is_unchanged(self):
        self.assertEqual(len(self.rom), self.cfg["total_file_bytes"])

    def test_the_compiled_player_chr_is_the_approved_artwork(self):
        """The strongest single claim in this suite: the bytes the PPU
        fetches player patterns from ARE the approved artwork, not something
        equivalent to it."""
        unit = player_chr(self.rom, self.cfg)
        self.assertEqual(sha_bytes := hashlib.sha256(
            unit[:APPROVED_CHR_BYTES]).hexdigest(), APPROVED_CHR_SHA,
            f"CHR unit {PLAYER_CHR_UNIT} is {sha_bytes}, not the approved "
            f"{APPROVED_CHR_BYTES}-byte artwork")

    def test_the_unused_tail_of_the_player_chr_unit_is_zero(self):
        """Twelve frames fill 768 of the 1,024-byte unit. A non-zero tail
        would mean something else had been packed in beside the player."""
        unit = player_chr(self.rom, self.cfg)
        self.assertEqual(set(unit[APPROVED_CHR_BYTES:]), {0})

    def test_the_compiled_sprite_palette_is_the_approved_one(self):
        syms = maplib.symbols(DEMO_MAP, DEMO_DBG)
        at = self.cfg["header_size"] + (syms["player_sprite_palette"] - 0x8000)
        self.assertEqual(list(self.rom[at:at + 4]), APPROVED_PALETTE)

    def test_the_frame_table_covers_all_twelve_frames_without_overlap(self):
        syms = maplib.symbols(DEMO_MAP, DEMO_DBG)
        at = self.cfg["header_size"] + (syms["player_frame_tile"] - 0x8000)
        table = list(self.rom[at:at + SPRITE_FRAMES])
        self.assertEqual(table,
                         [i * SPRITE_TILES for i in range(SPRITE_FRAMES)])
        used = [t + q for t in table for q in range(SPRITE_TILES)]
        self.assertEqual(len(set(used)), SPRITE_FRAMES * SPRITE_TILES)
        self.assertEqual(max(used), SPRITE_FRAMES * SPRITE_TILES - 1)

    def test_the_manifest_records_the_same_rom(self):
        """The manifest is the build's own account of itself. If it describes
        a different artifact, every figure quoted from it is about something
        else."""
        manifest = json.loads(DEMO_MANIFEST.read_text())
        nes = [a for a in manifest["artifacts"] if a["kind"] == "nes"]
        self.assertEqual(len(nes), 1, "one .nes artifact expected")
        self.assertEqual(nes[0]["sha256"], sha(DEMO_ROM))
        self.assertTrue(nes[0]["path"].endswith(f"{DEMO_NAME}.nes"))
        self.assertEqual(manifest["rom_configuration"]["mapper"],
                         self.cfg["mapper"])
        self.assertEqual(manifest["rom_configuration"]["prg_rom_bytes"],
                         self.cfg["prg_rom_bytes"])
        self.assertEqual(manifest["rom_configuration"]["chr_rom_bytes"],
                         self.cfg["chr_rom_bytes"])


# ------------------------------------------------- the engine is untouched
class GameHostEngineBaselinePreserved(unittest.TestCase):
    """CH001-D section 10: the original accepted engine ROM must remain
    reproducible and unmodified, and all binary differences explained."""

    @classmethod
    def setUpClass(cls):
        require_demo_build()
        if not BASELINE_ROM.exists():
            raise unittest.SkipTest("run `make world` first")
        cls.cfg = engine_config()
        cls.base = BASELINE_ROM.read_bytes()
        cls.demo = DEMO_ROM.read_bytes()

    def test_the_accepted_engine_identity_is_recorded(self):
        """**A PRESERVED IDENTITY, NOT A REBUILD TARGET, SINCE BPI-001.**

        This asserted the accepted engine ROM still rebuilt byte-identically,
        which conflated "a game-content build changes nothing" with "the
        engine never changes". The first is still true and is asserted by
        the region comparison below; the second stopped being true when
        BPI-001 began correcting engine defects, and the precedent for the
        disposition is this project's own R4 ROM, preserved and deliberately
        no longer reproduced.
        """
        record = (GAME / "ACCEPTED_ARTIFACTS.md").read_text()
        self.assertIn(BASELINE_SHA, record,
                      "the accepted engine ROM's identity is no longer "
                      "recorded, so the approval it attaches to cannot be "
                      "traced")
        self.assertIn("DELIBERATELY NO LONGER REPRODUCED", record)

    def test_every_difference_lies_in_the_sprite_palette_or_the_player_chr(self):
        """A hash comparison says the two ROMs differ and stops. This says
        WHERE, which is the claim that matters: everything outside these two
        regions -- all engine code, every map, every tileset, the font, the
        roster, all battle resources -- is byte-identical."""
        self.assertEqual(len(self.base), len(self.demo))
        syms = maplib.symbols(DEMO_MAP, DEMO_DBG)
        pal_lo = self.cfg["header_size"] \
            + (syms["player_sprite_palette"] - 0x8000)
        chr_lo = self.cfg["header_size"] + self.cfg["prg_rom_bytes"] \
            + PLAYER_CHR_UNIT * CHR_UNIT_BYTES
        allowed = set(range(pal_lo, pal_lo + 4)) \
            | set(range(chr_lo, chr_lo + CHR_UNIT_BYTES))

        differ = [i for i in range(len(self.base))
                  if self.base[i] != self.demo[i]]
        outside = [i for i in differ if i not in allowed]
        self.assertEqual(
            outside, [],
            f"{len(outside)} byte(s) differ outside the sprite palette and "
            f"CHR unit {PLAYER_CHR_UNIT}, first at 0x{outside[0]:06X}"
            if outside else "")
        self.assertGreater(len(differ), 0,
                           "the two ROMs are identical, so the artwork was "
                           "not integrated at all")

    def test_the_engine_ram_allocation_is_unchanged(self):
        """A game-content build allocates no RAM. Compared through the
        engine's own ledger rather than by eye."""
        base = maplib.ram_usage(maplib.parse_segments(
            BUILD / "jrpg-engine-demo.map"))
        demo = maplib.ram_usage(maplib.parse_segments(DEMO_MAP))
        self.assertEqual(base, demo)

    def test_the_engine_prg_bank_occupancy_is_unchanged(self):
        """The artwork is CHR. If a byte of PRG had moved, a code or data
        bank's occupancy would differ -- which would mean the integration had
        reached past the resources."""
        count = engine_config()["prg_bank_count"]
        base = maplib.bank_usage(
            maplib.parse_segments(BUILD / "jrpg-engine-demo.map"), count)
        demo = maplib.bank_usage(maplib.parse_segments(DEMO_MAP), count)
        self.assertEqual(base, demo)


# ---------------------------------------------------- behaviour, emulated
class GameEmulatedCelestinaRendering(unittest.TestCase):
    """The twelve frames as the engine selects them, under the project's own
    emulator. The Mesen item is the independent cross-check; this is the one
    that can be run in a second."""

    @classmethod
    def setUpClass(cls):
        require_demo_build()

    def setUp(self):
        self.s = CelestinaSession()

    def quadrants(self):
        """The player's four OAM entries as (y, tile, attr, x).

        `draw_player` is the first producer of the frame -- world_main runs
        ms_begin, draw_player, ent_draw_all, ms_end -- so the player owns
        slots 0 to 3 while it is on screen.
        """
        oam = self.s.nes.ppu.oam
        return [tuple(oam[i * 4:i * 4 + 4]) for i in range(SPRITE_TILES)]

    def frame_table(self):
        at = self.s.addr("player_frame_tile")
        return [self.s.prg(at + i) for i in range(SPRITE_FRAMES)]

    def test_every_facing_selects_its_own_frame_and_nothing_mirrors(self):
        """The engine computes `facing * 3 + pose` and reads the compiled
        table. What this checks is the OAM consequence: the four consecutive
        tiles the table names for THAT facing, palette 0, and BOTH FLIP BITS
        CLEAR -- the left and right artwork is authored explicitly, so a
        mirrored sprite would be a plausible-looking character with its
        features on the wrong side, which no tile-index check alone catches.
        """
        table = self.frame_table()
        seen = {}
        for mask, facing, name in ((BUTTON_DOWN, DIR_DOWN, "down"),
                                   (BUTTON_UP, DIR_UP, "up"),
                                   (BUTTON_LEFT, DIR_LEFT, "left"),
                                   (BUTTON_RIGHT, DIR_RIGHT, "right")):
            # A refused step still turns the player: player_try_step assigns
            # player_dir before any collision test. So this faces every
            # direction whether or not the ground ahead is walkable.
            self.s.press(mask)
            self.s.frames(20)
            self.assertEqual(self.s.u8("player_dir"), facing,
                             f"pressing {name} did not face {facing}")
            self.assertEqual(self.s.u8("player_pose"), POSE_STAND,
                             "a settled player must show the standing pose")

            quads = self.quadrants()
            want = table[facing * SPRITE_POSES + POSE_STAND]
            self.assertEqual(
                [q[1] for q in quads],
                [want + i for i in range(SPRITE_TILES)],
                f"{name}: OAM does not carry the compiled standing frame "
                f"(tiles {want}-{want + 3})")
            for i, q in enumerate(quads):
                self.assertEqual(
                    q[2], 0,
                    f"{name} quadrant {i}: OAM attribute ${q[2]:02X} -- "
                    f"palette 0 with both flip bits clear is required")
            seen[name] = want

        self.assertEqual(len(set(seen.values())), 4,
                         f"the four facings do not select four distinct "
                         f"frames: {seen}")

    def test_the_four_quadrants_form_one_sixteen_by_sixteen_block(self):
        """A quadrant at the wrong offset still draws the right artwork, in
        the wrong place. Placement needs its own check."""
        self.s.frames(20)
        q = self.quadrants()
        ys = [e[0] for e in q]
        xs = [e[3] for e in q]
        self.assertEqual(xs[1], (xs[0] + 8) & 0xFF, "top-right X")
        self.assertEqual(xs[2], xs[0], "bottom-left X")
        self.assertEqual(xs[3], (xs[0] + 8) & 0xFF, "bottom-right X")
        self.assertEqual(ys[1], ys[0], "top-right Y")
        self.assertEqual(ys[2], (ys[0] + 8) & 0xFF, "bottom-left Y")
        self.assertEqual(ys[3], (ys[0] + 8) & 0xFF, "bottom-right Y")

    def test_both_walking_poses_are_drawn_during_a_single_step(self):
        """Two walk frames alternating is what reads as walking rather than
        sliding. A pose that never appeared would leave the character gliding
        on one leg, which no still screenshot would show."""
        poses = set()
        self.s.nes.set_buttons(0, BUTTON_DOWN)
        for _ in range(40):
            self.s.frames(1)
            poses.add(self.s.u8("player_pose"))
        self.s.release()
        self.assertIn(POSE_A, poses, "step_a was never drawn")
        self.assertIn(POSE_B, poses, "step_b was never drawn")

    def test_walking_never_draws_another_direction_or_an_unknown_frame(self):
        """Over a continuous walk, every frame's OAM must be the compiled
        frame for the facing and pose the engine held on that frame or the
        one before. The lag is the OAM DMA -- `player_pose` is what the main
        thread has just computed, OAM is what the last vertical blank
        transferred -- and it is unchanged engine behaviour, so the check is
        written around it rather than asserting it away. Anything matching
        NEITHER would be a third frame nobody selected."""
        table = self.frame_table()

        def matches(quads, index):
            base = table[index]
            return [q[1] for q in quads] == \
                [base + i for i in range(SPRITE_TILES)]

        before = (self.s.u8("player_dir"), self.s.u8("player_pose"))
        current = lagged = neither = 0
        self.s.nes.set_buttons(0, BUTTON_DOWN)
        for _ in range(64):
            self.s.frames(1)
            now = (self.s.u8("player_dir"), self.s.u8("player_pose"))
            quads = self.quadrants()
            if matches(quads, now[0] * SPRITE_POSES + now[1]):
                current += 1
            elif matches(quads, before[0] * SPRITE_POSES + before[1]):
                lagged += 1
            else:
                neither += 1
            before = now
        self.s.release()
        self.assertEqual(
            neither, 0,
            f"{neither} of 64 frames drew a frame that neither the live nor "
            f"the previous (facing, pose) selects ({current} current, "
            f"{lagged} lagged by the OAM DMA)")
        self.assertGreater(current + lagged, 0)

    def test_the_standing_pose_returns_when_movement_stops(self):
        self.s.nes.set_buttons(0, BUTTON_DOWN)
        self.s.frames(20)
        self.s.release()
        self.s.frames(40)
        self.assertEqual(self.s.u8("player_step"), 0)
        self.assertEqual(self.s.u8("player_pose"), POSE_STAND)

    def test_the_engine_reports_no_fault_while_celestina_walks(self):
        self.s.nes.set_buttons(0, BUTTON_DOWN)
        self.s.frames(120)
        self.s.release()
        self.s.frames(30)
        self.assertEqual(self.s.u16("missed_count"), 0)
        self.assertEqual(self.s.u16("demo_errors"), 0)


if __name__ == "__main__":
    unittest.main()
