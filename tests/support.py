#!/usr/bin/env python3
"""Shared fixtures for the host-side test suite.

Three distinct kinds of test live in tests/, and they are never conflated:

  HOST       inspects build artifacts on this machine (ROM image, map file,
             manifest, generated assets). Proves the ROM is well formed.
  EMULATED   executes the ROM in tools/nesemu, a purpose-built verification
             emulator. Proves the program behaves as intended under a model of
             the hardware. Weaker than real hardware; see the emulator's own
             docstring for exactly what it does not model.
  PHYSICAL   requires a real NES and is NOT automated. See
             docs/hardware/PHYSICAL_VALIDATION.md. No physical result is ever
             reported by this suite.

Test class names carry the prefix so a reader of the output can tell them apart.
"""
import json
import os
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
BUILD = REPO / "build"
ROM = BUILD / "m0-diagnostics.nes"
PRG = BUILD / "m0-diagnostics.prg"
CHR = BUILD / "m0-diagnostics.chr"
MAP = BUILD / "m0-diagnostics.map"
DBG = BUILD / "m0-diagnostics.dbg"
MANIFEST = BUILD / "m0-diagnostics-manifest.json"
CONFIG = REPO / "config" / "rom.json"

sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "assets" / "diagnostics"))

import maplib  # noqa: E402
import romsig  # noqa: E402
from nesemu.nes import NES  # noqa: E402
from nesemu import screen  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_SELECT, BUTTON_START,  # noqa
                        BUTTON_UP, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT)

# Menu item index -> the app_state the selection produces.
MENU_STATUS, MENU_GRAPHICS, MENU_CONTROLLER, MENU_AUDIO = 0, 1, 2, 3
MENU_PRGBANK, MENU_CHRBANK, MENU_MIRROR, MENU_SAVEMEM = 4, 5, 6, 7
MENU_TIMING, MENU_STRESS = 8, 9

# NTSC vertical blank, in CPU cycles: 20 scanlines * 341 dots / 3.
VBLANK_CYCLES = 2273


# ---------------------------------------------------------------- run tiers
#
# Two tests of ~480 -- the 36,230-frame player-only and NPC-inclusive
# stability runs -- are 25 of the suite's 39 minutes. They are mandatory for a
# milestone qualification gate and wasteful as an iteration loop, and running
# the whole suite five times to find stale assertions cost most of a working
# day during M1-D.0.
#
# So: `make test-quick` sets JRPG_QUICK=1 and the long runs skip themselves.
# `make test` is the gate and runs everything. A quick run REPORTS ITS SKIPS,
# so it can never be mistaken for a gate run -- a gate run has none.
QUICK = os.environ.get("JRPG_QUICK") == "1"


def skip_if_quick(test, what):
    """Skip a long-running test under `make test-quick`, loudly."""
    if QUICK:
        test.skipTest(
            f"{what} is a qualification-gate run, skipped because JRPG_QUICK=1. "
            f"Use `make test` for the gate -- it must report zero skips.")


def require_build():
    missing = [str(p) for p in (ROM, PRG, CHR, MAP, MANIFEST) if not p.exists()]
    if missing:
        raise unittest.SkipTest("run `make build` first; missing: "
                                + ", ".join(missing))


def config():
    return json.loads(CONFIG.read_text())


def symbols():
    return maplib.symbols(MAP, DBG)


class Session:
    """A booted ROM plus helpers for reading its RAM by linker symbol name."""

    def __init__(self, boot_frames=8, **kwargs):
        require_build()
        self.sym = symbols()
        self.nes = NES(str(ROM), **kwargs)
        self.nes.reset()
        if boot_frames:
            self.nes.run_frames(boot_frames)

    # -------------------------------------------------------- RAM accessors
    def addr(self, name):
        return self.sym[name]

    def u8(self, name, offset=0):
        return self.nes.ram[(self.sym[name] + offset) & 0x07FF]

    def u16(self, name):
        base = self.sym[name] & 0x07FF
        return self.nes.ram[base] | (self.nes.ram[base + 1] << 8)

    def nvram(self, offset, length=1):
        return bytes(self.nes.mapper.prg_ram[offset:offset + length])

    def nt_byte(self, col, row, page=0):
        return self.nes.ppu.vram_read(0x2000 + page * 0x400 + row * 32 + col)

    # ------------------------------------------------------------- controls
    def press(self, mask, settle=60):
        """Press and release `mask`, waiting for the ROM to observe both.

        A forced-blank screen redraw runs with NMI disabled, so the ROM does not
        sample the controller for a frame or two around a transition. Waiting on
        the ROM's own pad1 variable makes input deterministic regardless of how
        long a transition takes, which a fixed frame count cannot do.
        """
        self.nes.set_buttons(0, mask)
        self._wait_pad(mask, settle)
        self.nes.run_frames(3)          # let the main loop consume pad1_new
        self.nes.set_buttons(0, 0)
        self._wait_pad(0, settle)
        self.nes.run_frames(2)

    def _wait_pad(self, want, limit):
        for _ in range(limit):
            self.nes.run_frames(1)
            if self.u8("pad1") == want:
                return
        raise AssertionError(
            f"the ROM never observed pad1 = ${want:02X} within {limit} frames "
            f"(it reads ${self.u8('pad1'):02X})")

    def hold(self, mask, frames):
        self.nes.set_buttons(0, mask)
        self.nes.run_frames(frames)

    def release(self, frames=2):
        self.nes.set_buttons(0, 0)
        if frames:
            self.nes.run_frames(frames)

    def frames(self, count):
        self.nes.run_frames(count)

    def open_menu_item(self, index, settle=4):
        """From the main menu, move to `index` and select it."""
        for _ in range(index):
            self.press(BUTTON_DOWN)
        self.press(BUTTON_A)
        self.frames(settle)

    def row(self, r, page=0):
        return screen.read_row(self.nes, r, page)

    def text(self, col, row, length, page=0):
        return screen.read_text(self.nes, col, row, length, page)

    def dump(self, page=0):
        return screen.dump(self.nes, page)

    def contains(self, needle, page=0):
        return screen.contains(self.nes, needle, page)


# --------------------------------------------------------- the world engine
# The production ROM is a SECOND target with its own artifacts and its own
# symbol set. Everything above addresses the accepted M0 diagnostic ROM and
# must keep doing so, so the world engine gets its own paths and session type
# rather than a mode flag on the existing one.
WORLD_ROM = BUILD / "jrpg-engine-demo.nes"
WORLD_MAP = BUILD / "jrpg-engine-demo.map"
WORLD_DBG = BUILD / "jrpg-engine-demo.dbg"


def require_world_build():
    missing = [str(p) for p in (WORLD_ROM, WORLD_MAP, WORLD_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest("run `make world` first; missing: "
                                + ", ".join(missing))


def world_symbols():
    return maplib.symbols(WORLD_MAP, WORLD_DBG)


class WorldSession(Session):
    """A booted production ROM. Same controller and RAM helpers as Session.

    Reads of PRG resources go through the mapper, not through a copy, so a test
    reading a compiled map reads it through the same window the engine does.
    """

    def bank_read(self, bank, addr):
        """One byte from a switchable PRG bank, WITHOUT disturbing the ROM.

        The emulator's PRG image is indexed directly rather than through the
        mapper, because mapping the bank in would change what the running ROM
        sees. Every switchable bank is linked at $8000 (invariant 11), so the
        offset within the bank is `addr - $8000`.

        **ON `WorldSession` RATHER THAN ON `ProbeSession`, WHERE IT WAS.**
        BPI-001-R1 needed a battle test to read bank 4's displacement ramp,
        and the alternative was a second copy of this arithmetic in the test
        -- the defect class this project has recorded four times. `bank_read`
        is not specific to the probe build; it is specific to the banking
        contract, which every production session shares.
        """
        if not 0x8000 <= addr <= 0x9FFF:
            raise AssertionError(f"${addr:04X} is outside window A")
        return self.nes.mapper.cart.prg[bank * 8192 + (addr - 0x8000)]

    # The artifact set this session type boots. A SUBCLASS OVERRIDES THESE
    # rather than the constructor, so there is one boot sequence and one
    # readiness definition for every build of the production engine -- see
    # AxisSession below.
    ARTIFACTS = staticmethod(lambda: (WORLD_ROM, WORLD_MAP, WORLD_DBG))
    REQUIRE = staticmethod(lambda: require_world_build())

    # **ON `WorldSession`, NOT `PartySession`, AND THAT MATTERS.**
    # `party.s` is linked into the PRODUCTION ROM, so the party arrays exist
    # in every world session -- and the battle scene reads them. These lived
    # on `PartySession` while only the fixture used them, so a battle test
    # could not reach them at all.
    def party_addresses(self):
        """-> frozenset of EVERY byte the party arrays occupy.

        **A SET AND NOT A RANGE, AND THAT IS A CORRECTION.** `party_block`
        returned `(min, max + PTY_MAX)` over all of `PTY_ARRAYS`, which was
        right while the arrays were one run. 022-C §8 moved `pty_res` and
        `pty_lck` to the end of BSS, so that span came to cover **every
        `bt_*` battle variable** -- 25 bytes of unrelated state. Two oracles
        were reading it: the isolation test excluded those bytes from
        "outside the party", so a `party_put` that corrupted `bt_flags`
        would have passed; and a battle test compared the whole span and
        failed on `bt_pose` changing during an animation, which is correct
        behaviour.

        Both symptoms are the same mistake -- a RANGE standing in for a SET
        after the set stopped being contiguous -- and the set cannot make it.
        """
        return frozenset(
            self.addr(n) + i for n in PTY_ARRAYS for i in range(PTY_MAX))

    def party_core_block(self):
        """-> (first, last_exclusive) of the TWENTY CONSECUTIVE M2-C arrays.

        For the one question that really is about a contiguous run: whether
        the fixture's canary sits immediately above the arrays it watches.
        Contiguity is ASSERTED rather than assumed, so the day someone
        inserts a declaration into the middle this raises instead of
        silently widening.
        """
        # **THE TWENTY ARRAYS M2-C DECLARED, WHICH ARE CONSECUTIVE.**
        # `pty_res` and `pty_lck` are not among them: 022-C §8 put the eight
        # authorized bytes at the END of BSS, because declaring them beside
        # the others relocated twenty-four `bt_*` addresses and §18 makes
        # that a stop condition. Resolved HERE rather than as a class
        # attribute because `PTY_ARRAYS` is defined further down the module
        # than `WorldSession` is.
        addrs = sorted(self.addr(n) for n in PTY_ARRAYS[:20])
        for a, b in zip(addrs, addrs[1:]):
            if b != a + PTY_MAX:
                raise AssertionError(
                    f"the twenty M2-C party arrays are no longer "
                    f"consecutive: ${a:04X} is followed by ${b:04X}, not "
                    f"${a + PTY_MAX:04X}")
        return addrs[0], addrs[-1] + PTY_MAX

    def __init__(self, boot_frames=10, **kwargs):
        self.REQUIRE()
        rom, mapfile, dbg = self.ARTIFACTS()
        self.sym = maplib.symbols(mapfile, dbg)
        self.nes = NES(str(rom), **kwargs)
        self.nes.reset()
        if boot_frames:
            self.nes.run_frames(boot_frames)
        self.wait_ready()

    def wait_ready(self, limit=120):
        """Wait until a scene is actually on screen.

        A FIXED FRAME COUNT IS NOT ENOUGH, and this is the second time that
        lesson has cost something in this project. M1-B's scene load took about
        three frames of forced blank; M1-C's fills BOTH physical nametables and
        takes about fifteen. Every route-based test silently began pressing
        buttons before the scene existed, and thirty-three of them failed in a
        way that looked like a movement regression.

        The readiness condition is the ROM's own: demo_redraw is cleared when
        the scene load starts and the frame counter advances once rendering
        resumes. Waiting on the ROM's state rather than on a count is the same
        rule Session.press already follows for the controller.

        THE PLAYER SPRITE IS PART OF READINESS, and it is the last thing to
        arrive. A background scene can be fully drawn while OAM still holds the
        parked buffer, because the metasprite is composed after camera_commit
        and does not reach real OAM until the NEXT frame's DMA. A test reading
        OAM at that moment sees y=$FF, x=$FF, attr=$03 in every slot -- which
        is not a metasprite defect but looks exactly like one, and it failed
        five assertions in EmulatedPlayerMetasprite that way. Waiting for slot
        0 to stop being parked waits for the thing the tests read.
        """
        parked = 0xFF
        for _ in range(limit):
            if self.u8("demo_redraw") == 0 and self.u8("player_step") == 0:
                before = self.u16("frame_count")
                self.nes.run_frames(2)
                if self.u16("frame_count") != before \
                        and self.nes.ppu.oam[0] != parked:
                    return True
            self.nes.run_frames(1)
        raise AssertionError(
            f"no scene became ready within {limit} frames "
            f"(demo_redraw={self.u8('demo_redraw')}, "
            f"OAM slot 0 y=${self.nes.ppu.oam[0]:02X})")

    def press(self, mask, settle=60):
        super().press(mask, settle)
        # A map or region change triggers a full scene rebuild in forced blank,
        # which takes about fifteen frames. Waiting for it here means no test
        # has to know that number.
        if self.u8("demo_redraw") != 0:
            self.wait_ready()

    # THE DIAGNOSTIC MAP SELECTOR HAS ONE DEFINITION, HERE.
    #
    # M1-D.4 gave A to the production interaction button, so cycling the map
    # is now `B held + A` -- the gesture shape `B held + SELECT` already
    # established for the vblank timing band. Assignment 012 §1 requires this
    # to be centralised rather than spelled out at every call site: there were
    # about seventy, and three private copies of a route finder already cost a
    # day during M1-D.3.
    #
    # BOTH BUTTONS GO DOWN ON THE SAME FRAME, which matters. `handle_input`
    # checks A first and returns, so a simultaneous press cycles the map and
    # never reaches B's region handler -- one scene reload, no region churn.
    # Pressing B first works too, but costs an extra reload and a region
    # advance that the map change then erases; `cycle_map_sequential` does
    # that deliberately, for the test that qualifies it.
    MAP_SELECT = BUTTON_A | BUTTON_B

    def cycle_map(self, settle=60):
        """Advance `demo_map` by one, the way a reviewer does."""
        self.press(self.MAP_SELECT, settle)

    def cycle_map_sequential(self, settle=60):
        """The same, but with B pressed and held BEFORE A goes down.

        Qualifies assignment 012 §1's "simultaneous and sequential modifier
        presses", including that pressing B first initiates a region reload.
        """
        self.nes.set_buttons(0, BUTTON_B)
        self._wait_pad(BUTTON_B, settle)
        self.nes.run_frames(3)
        if self.u8("demo_redraw") != 0:
            self.wait_ready()
        self.nes.set_buttons(0, BUTTON_B | BUTTON_A)
        self._wait_pad(BUTTON_B | BUTTON_A, settle)
        self.nes.run_frames(3)
        self.nes.set_buttons(0, 0)
        self._wait_pad(0, settle)
        if self.u8("demo_redraw") != 0:
            self.wait_ready()

    def u8_at(self, addr):
        """One byte at a raw address.

        For an element of a per-slot array: `u8_at(addr("ent_def") + slot)`.
        `u8` takes a symbol name and so cannot index into one.
        """
        return self.nes.cpu_read(addr)

    def prg(self, addr):
        """Read one byte through the CPU bus, so banking applies."""
        return self.nes.mapper.prg_read(addr)

    def attr_byte(self, index, page=0):
        """One of the 64 attribute bytes of a nametable, from PPU memory."""
        return self.nes.ppu.vram_read(0x23C0 + page * 0x400 + index)

    def background_on(self):
        return bool(self.nes.ppu.mask & 0x08)

    def measure_forced_blank(self, limit_frames=30):
        """Cycles the next forced-blank window lasts, measured instruction by
        instruction: from background rendering being switched off to it being
        switched back on.

        Returns (cycles, instructions). Raises if no window starts, because a
        silent zero would look like a very fast renderer.
        """
        budget = limit_frames * 29781
        start = None
        instructions = 0
        spent = 0
        while spent < budget:
            before = self.nes.cpu.cycles
            self.nes.step_instruction()
            spent += self.nes.cpu.cycles - before
            instructions += 1
            if start is None:
                if not self.background_on():
                    start = self.nes.cpu.cycles
                    instructions = 0
            elif self.background_on():
                return self.nes.cpu.cycles - start, instructions
        raise AssertionError(
            f"no forced-blank window completed within {limit_frames} frames")


# ------------------------------------------------- the isolated test build ---
# ASSIGNMENT 015-A SECTION 2. The single-axis scrolling environments and the
# clamped-arrival transition are TEST FIXTURES, and §2 is explicit that making
# a fixture merely unreachable through ordinary gameplay is not enough: it must
# be compiled through a separate resource tree or an isolated test build.
#
# `make axis-fixture` is that build. Same engine sources, same
# config/engine-demo.json, a resource root under tests/fixtures and its own
# generated-asset and object directories, so nothing it produces can reach the
# production artifact. The production ROM is unchanged and byte-identical
# across this whole addition.
#
# WHAT THE FIXTURE PROVES AND WHAT IT DOES NOT. An observation on this ROM is
# evidence about the ENGINE in a camera state no authored map can reach. It is
# NOT evidence about the shipped game's content, and a figure measured here
# must never be quoted as a production measurement.
# The generated-asset directories of the two builds. The fixture build's
# overrides are what keep them apart.
WORLD_GEN = BUILD / "generated"
AXIS_GEN = BUILD / "generated-axis"


def world_defs(gen=WORLD_GEN):
    """The assembly-time constants the asset compiler generated, as ints.

    Read from the file rather than kept as a literal: `WORLD_MAP_COUNT` is a
    property of the compiled resource set, and the fixture build has a
    different one.
    """
    import re
    out = {}
    for line in (gen / "world_defs.inc").read_text().splitlines():
        m = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*(\$?[0-9A-Fa-f]+)\s*$", line)
        if m:
            text = m.group(2)
            out[m.group(1)] = int(text[1:], 16) if text.startswith("$") \
                else int(text)
    return out


AXIS_ROM = BUILD / "jrpg-axis-fixture.nes"
AXIS_MAP = BUILD / "jrpg-axis-fixture.map"
AXIS_DBG = BUILD / "jrpg-axis-fixture.dbg"

# Map ids in the fixture resource tree, which is a two-map set of its own and
# shares no id space with the authored game.
AXIS_CORRIDOR = 0       # 32 x 15 -- scrolls in X only
AXIS_SHAFT = 1          # 16 x 30 -- scrolls in Y only


def require_axis_build():
    missing = [str(p) for p in (AXIS_ROM, AXIS_MAP, AXIS_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest("run `make axis-fixture` first; missing: "
                                + ", ".join(missing))


CAP_ROM = BUILD / "jrpg-capacity-fixture.nes"
CAP_MAP = BUILD / "jrpg-capacity-fixture.map"
CAP_DBG = BUILD / "jrpg-capacity-fixture.dbg"
CAP_GEN = BUILD / "generated-capacity"
CAP_MAP_ID = 0          # the one-map capacity set


def require_capacity_build():
    missing = [str(p) for p in (CAP_ROM, CAP_MAP, CAP_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest("run `make capacity-fixture` first; missing: "
                                + ", ".join(missing))


class AxisSession(WorldSession):
    """A booted isolated test build. Identical engine, fixture resources.

    Everything WorldSession provides applies unchanged, because the only
    difference between the two ROMs is which resource tree was compiled into
    them.
    """

    ARTIFACTS = staticmethod(lambda: (AXIS_ROM, AXIS_MAP, AXIS_DBG))
    REQUIRE = staticmethod(lambda: require_axis_build())


class CapacitySession(WorldSession):
    """A booted capacity fixture: one 60 x 128 map, at the row-addressing
    limit and well past 8-bit world pixel coordinates.

    A SECOND isolated build rather than a third map in the axis tree: 7,961
    bytes of an 8,192-byte PRG bank leaves no room beside the other two.
    """

    ARTIFACTS = staticmethod(lambda: (CAP_ROM, CAP_MAP, CAP_DBG))
    REQUIRE = staticmethod(lambda: require_capacity_build())


# ------------------------------------------- the M2-A banked-execution probe
# A THIRD isolated test build, assignment 017 §6. It differs from the axis and
# capacity fixtures in WHAT it adds rather than in which resources it
# compiles: `WORLD_EXTRA` links src/world/bank_probe.s and `-DFARCALL_PROBE=1`
# turns on demo.s's one-line call site. It uses the AUTHORED resources, so the
# far-call convention is exercised while the real exploration engine runs.
#
# The production ROM gets neither the module nor the define, so PRG bank 2
# stays $FF filler there.
PROBE_ROM = BUILD / "jrpg-probe-fixture.nes"
PROBE_MAP = BUILD / "jrpg-probe-fixture.map"
PROBE_DBG = BUILD / "jrpg-probe-fixture.dbg"
PROBE_GEN = BUILD / "generated-probe"

#: The switchable PRG bank the probe occupies, and the banks a far call may
#: target. These mirror src/world/world.inc; `HostBankedExecutionAbi` asserts
#: they still agree with it.
PROBE_BANK = 2
FAR_BANK_FIRST, FAR_BANK_LAST = 2, 61
FAR_ADDR_FIRST, FAR_ADDR_LAST = 0x8000, 0x9FFF


def require_probe_build():
    missing = [str(p) for p in (PROBE_ROM, PROBE_MAP, PROBE_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest("run `make probe-fixture` first; missing: "
                                + ", ".join(missing))


class ProbeSession(WorldSession):
    """A booted M2-A probe build: the production engine plus one far call per
    frame into PRG bank 2.
    """

    ARTIFACTS = staticmethod(lambda: (PROBE_ROM, PROBE_MAP, PROBE_DBG))
    REQUIRE = staticmethod(lambda: require_probe_build())


# ----------------------------------- the M2-B text-rendering demonstration
# A FOURTH isolated test build, assignment 018 §6: the production engine plus
# `src/world/text_probe.s` and two conditional call sites in `demo.s`. The
# production ROM gets neither.
TEXT_ROM = BUILD / "jrpg-text-fixture.nes"
TEXT_MAP = BUILD / "jrpg-text-fixture.map"
TEXT_DBG = BUILD / "jrpg-text-fixture.dbg"
TEXT_GEN = BUILD / "generated-text"

#: The font contract, mirrored from the generated world_text.inc.
#: `HostProductionFont` asserts these still agree with it.
WTEXT_TILE_BASE = 128
WTEXT_FIRST_CHAR, WTEXT_LAST_CHAR = 32, 94
WTEXT_MAX = 16
NT_BASE = 0x2000


def require_text_build():
    missing = [str(p) for p in (TEXT_ROM, TEXT_MAP, TEXT_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest("run `make text-fixture` first; missing: "
                                + ", ".join(missing))


def wtext_tile(ch):
    """THE INDEPENDENT EXPECTATION for one character.

    tile = WTEXT_TILE_BASE + (ascii - WTEXT_FIRST_CHAR), with anything outside
    the repertoire rendering as a space -- NOT dropped, because dropping it
    would shift everything after it.

    Computed here from the documented contract rather than read from the ROM,
    so it cannot agree with the renderer by construction.
    """
    c = ord(ch)
    if not WTEXT_FIRST_CHAR <= c <= WTEXT_LAST_CHAR:
        c = WTEXT_FIRST_CHAR
    return WTEXT_TILE_BASE + (c - WTEXT_FIRST_CHAR)


def wtext_decode(tile):
    """THE INVERSE of `wtext_tile`, for reading text OUT of the nametable.

    A tile outside the font's range decodes to `.` rather than raising, so a
    caller comparing a whole field sees WHERE it went wrong instead of only
    that it did. The alternate (highlight) glyph set decodes to the same
    character, because it is the same artwork plane-swapped.
    """
    if WTEXT_TILE_ALT_BASE <= tile < WTEXT_TILE_ALT_BASE + 63:
        tile = tile - WTEXT_TILE_ALT_BASE + WTEXT_TILE_BASE
    if not WTEXT_TILE_BASE <= tile < WTEXT_TILE_BASE + 63:
        return "."
    return chr(WTEXT_FIRST_CHAR + tile - WTEXT_TILE_BASE)


def wtext_expected(text):
    return [wtext_tile(ch) for ch in text]


class TextSession(WorldSession):
    """A booted M2-B text demonstration build."""

    ARTIFACTS = staticmethod(lambda: (TEXT_ROM, TEXT_MAP, TEXT_DBG))
    REQUIRE = staticmethod(lambda: require_text_build())

    def nt_row(self, row, col=0, length=32):
        """Tiles from nametable 0, as the PPU holds them."""
        base = NT_BASE + row * 32 + col
        return [self.nes.ppu.vram_read(base + i) for i in range(length)]


# ----------------------------------- the M2-C party-state qualification -----
# A FIFTH isolated test build, assignment 019 §6: the production engine plus
# `src/world/party_probe.s` and two conditional call sites in `demo.s`. The
# production ROM gets neither -- it DOES get `party.s`, which is the
# deliverable.
PARTY_ROM = BUILD / "jrpg-party-fixture.nes"
PARTY_MAP = BUILD / "jrpg-party-fixture.map"
PARTY_DBG = BUILD / "jrpg-party-fixture.dbg"
PARTY_GEN = BUILD / "generated-party"

#: The party contract, mirrored from src/world/world.inc. Host tests assert
#: these still agree with it, so a change there fails loudly here.
PTY_MAX = 4
#: The roster's own name field, generated into `world_party.inc`. 020-D §2
#: asked that the battle panel not quietly narrow it.
PTY_NAME_MAX = 9
PTY_EMPTY = 0xFF
#: Field ids, in the order world.inc declares them.
PF = {
    "ID": 0, "LEVEL": 1, "XP": 2, "HP": 3, "HP_MAX": 4, "MP": 5,
    "MP_MAX": 6, "ATK": 7, "DEF": 8, "AGI": 9, "MAG": 10,
    "EQ_WEAPON": 11, "EQ_ARMOR": 12, "EQ_ACCESSORY": 13, "STATUS": 14,
    # ---- M2-F.1, 022-C §8.2 ----
    "RES": 15, "LCK": 16,
}
PF_RES = 15
PF_LCK = 16
#: 15 -> 17 at M2-F.1 (022-C §8.2): PF_RES and PF_LCK are APPENDED, so every
#: existing field id keeps its value. A renumbering would silently repoint
#: every caller.
PF_COUNT = 17
#: Which fields are two bytes wide, as `pf_width` in party.s states.
PF_WIDE = {"XP", "HP", "HP_MAX", "MP", "MP_MAX"}
#: The probe's known pattern, from src/world/party_probe.s.
PTP_HP_BASE, PTP_MP_BASE, PTP_XP_BASE, PTP_LEVEL_BASE = 100, 200, 1000, 5
PTP_PERIOD = 64
PTP_CANARY, PTP_CANARY_LEN = 0xA5, 8

#: The RAM arrays, in the order ram_world.s declares them. Used to compute the
#: party block's extent so a test can snapshot everything OUTSIDE it.
PTY_ARRAYS = (
    "pty_id", "pty_level", "pty_atk", "pty_def", "pty_agi", "pty_mag",
    "pty_eq_wep", "pty_eq_arm", "pty_eq_acc", "pty_status",
    "pty_xp_lo", "pty_xp_hi", "pty_hp_lo", "pty_hp_hi",
    "pty_hpmax_lo", "pty_hpmax_hi", "pty_mp_lo", "pty_mp_hi",
    "pty_mpmax_lo", "pty_mpmax_hi",
    # ---- M2-F.1, the eight authorized bytes ----
    "pty_res", "pty_lck",
)


# ------------------------------------------------------------- M2-F.3 ----
# **THE RESOLVER IS PRODUCTION SINCE 023-D, SO THIS FIXTURE IS NOT WHAT MAKES
# IT EXIST.** `combat_resolve.s` is in `WORLD_OWN` and every resolver test
# except one runs on `WorldSession`. The fixture is retained for two things:
# the twelve isolated-build negative controls, and `RESOLVER_TEST_HOOKS` --
# the test-only cost injection, which the production build does not define
# because every authorized action is zero-cost.
RESOLVER_ROM = BUILD / "jrpg-resolver-fixture.nes"
RESOLVER_MAP = BUILD / "jrpg-resolver-fixture.map"
RESOLVER_DBG = BUILD / "jrpg-resolver-fixture.dbg"


def require_resolver_build():
    missing = [str(p) for p in (RESOLVER_ROM, RESOLVER_MAP, RESOLVER_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest("run `make resolver-fixture` first; missing: "
                                + ", ".join(missing))


def require_party_build():
    missing = [str(p) for p in (PARTY_ROM, PARTY_MAP, PARTY_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest("run `make party-fixture` first; missing: "
                                + ", ".join(missing))


def character_roster(root=None):
    """THE INDEPENDENT EXPECTATION: the authored roster, from its JSON.

    Read from `assets/world/characters/*.json` -- the content the asset
    compiler consumed -- and NOT from the generated include and NOT from the
    ROM. A test that asked the build what it had emitted and then checked it
    against the build would pass whatever it did.

    -> (characters in id order, starting character ids in slot order)
    """
    root = pathlib.Path(root or (REPO / "assets" / "world"))
    files = sorted((root / "characters").glob("*.json"))
    if len(files) != 1:
        raise AssertionError(
            f"{root}/characters holds {len(files)} rosters; exactly one is "
            f"compiled")
    d = json.loads(files[0].read_text())
    chars = d["characters"]
    by_name = {c["name"]: i for i, c in enumerate(chars)}
    return chars, [by_name[n] for n in d["starting_party"]]


def party_expected_after_probe_setup():
    """The state `ptp_init` establishes, derived independently.

    The probe recomputes its expectations from the slot index and the ROM
    tables; this recomputes them a THIRD time from the authored JSON. Where
    the two disagree, the JSON is right -- it is the input.
    """
    chars, _start = character_roster()
    out = []
    for slot in range(PTY_MAX):
        c = chars[slot]
        out.append({
            "ID": slot,
            "LEVEL": PTP_LEVEL_BASE + slot,
            "XP": PTP_XP_BASE + slot,
            "HP": PTP_HP_BASE + slot,
            "MP": PTP_MP_BASE + slot,
            "HP_MAX": c["hp_max"],
            "MP_MAX": c["mp_max"],
            "ATK": c["attack"],
            "DEF": c["defense"],
            "AGI": c["agility"],
            "MAG": c["magic"],
            "EQ_WEAPON": c["equipment"]["weapon"],
            "EQ_ARMOR": c["equipment"]["armor"],
            "EQ_ACCESSORY": c["equipment"]["accessory"],
            "STATUS": slot + 1,
        })
    return out



class PartySession(WorldSession):
    """A booted M2-C party-state qualification build."""

    ARTIFACTS = staticmethod(lambda: (PARTY_ROM, PARTY_MAP, PARTY_DBG))
    REQUIRE = staticmethod(lambda: require_party_build())

    def field(self, slot, name):
        """Read one field straight out of RAM, bypassing party_get.

        DELIBERATELY NOT THROUGH THE ACCESSOR. A test that read a field with
        the same routine it is testing could not distinguish a correct value
        from a consistently wrong address.
        """
        base = {"ID": "pty_id", "LEVEL": "pty_level", "ATK": "pty_atk",
                "DEF": "pty_def", "AGI": "pty_agi", "MAG": "pty_mag",
                "EQ_WEAPON": "pty_eq_wep", "EQ_ARMOR": "pty_eq_arm",
                "EQ_ACCESSORY": "pty_eq_acc", "STATUS": "pty_status",
                "XP": "pty_xp_lo", "HP": "pty_hp_lo",
                "HP_MAX": "pty_hpmax_lo", "MP": "pty_mp_lo",
                "MP_MAX": "pty_mpmax_lo",
            # ---- M2-F.1, 022-C §8 ----
            "RES": "pty_res", "LCK": "pty_lck"}[name]
        a = self.addr(base) + slot
        lo = self.nes.cpu_read(a)
        if name not in PF_WIDE:
            return lo
        return lo | (self.nes.cpu_read(a + PTY_MAX) << 8)


# ----------------------------------- M2-D: the battle scene -----------------
#: The battle scene's state, mirrored from src/world/world.inc. Host tests
#: assert these still agree with it.
BT_PHASE = {"OFF": 0, "ENTER": 1, "MENU": 2, "SUBMENU": 3, "TARGET": 4,
            "ANIM": 5, "EXIT": 6}
BT_F_TSIDE, BT_F_ALL, BT_F_EXIT, BT_F_REDRAW, BT_F_CURSOR = 1, 2, 4, 8, 16
BT_CMD = {"ATTACK": 0, "MAGIC": 1, "SKILL": 2, "DEFEND": 3, "ITEM": 4,
          "FLEE": 5}
BT_CMD_COUNT = 6
#: 026-G-R1: the absent-command sentinel, mirroring `world.inc`. A compacted
#: menu has rows below its last command, and a character can lack a category.
BT_CMD_NONE = 0xFF
#: 027: the terminal outcomes in `cb_outcome`, mirroring `world.inc`.
CB_OUT = {"NONE": 0, "VICTORY": 1, "DEFEAT": 2, "ESCAPE": 3}
#: 027-D: the persistent status bits exported into `pty_status`.
PTY_ST_POISON, PTY_ST_BLIND = 0x01, 0x02
#: **BPI-001-R1 §1: 48 FRAMES OF DURATION, 32 PIXELS OF REACH, DECOUPLED.**
#: They were one number -- the displacement was the triangle phase shifted
#: left once, so the reach was twice the half-duration and raising the
#: duration alone would have carried the actor 48 pixels. `BT_ADV_PIXELS` is
#: the reach, `BT_ANIM_FRAMES` is only the duration, and
#: `HostBattleTimingMirror` pins both against `world.inc` AND asserts the
#: shift is gone, so the two cannot silently become one again.
BT_ANIM_FRAMES = 48
BT_ADV_PIXELS = 32
BT_ADV_HALF = BT_ANIM_FRAMES // 2
#: The outcome's reading hold (023-D.1 P01) and the damage reaction's span
#: (BPI-001-B). §1 of R1 leaves both unchanged, and they are mirrored here so
#: `HostBattleTimingMirror` covers all four of the battle's timing constants
#: rather than the two it could find.
BT_READ_FRAMES = 48
#: F7-PRES-002. The enemy death dissolve: four stages of eight frames.
#: Mirrored from `world.inc` and pinned by `HostBattleTimingMirror`.
BT_DEATH_FRAMES = 32
#: The resolver's playback stage: every entry of the action has
#: resolved by the time it is reached, which is what makes it the
#: right moment to read an accumulated per-entry set like `bt_ehit`.
ACT_STAGE_PLAY = 7
#: 027-R3.1's reading interval between the damage reaction and the
#: dissolve. A PROVISIONAL presentation parameter; mirrored from
#: `world.inc` and pinned by `HostBattleTimingMirror`.
BT_DEATH_HOLD = 24
BT_HURT_FRAMES = 20
#: THE STRUCK ENEMY IS ABSENT WHILE `anm_timer` IS ABOVE THIS -- mirrors
#: world.inc, and `HostBattleTimingMirror` pins every harness literal to it.
BT_HURT_HIDE = 8
#: The switchable bank the battle scene's code and its tables occupy, reached
#: by one far call per frame. `bank_read` needs it to read `bt_adv_ramp`
#: without mapping the bank in under the running ROM.
BT_BANK = 4
BT_NO_MARK = 0xFF
#: The composition contract, from BATTLE_SCENE.md §4.
BT_COLS, BT_FIELD_ROWS = 32, 18
#: The interface's background palette, which owns every tile row past the
#: battlefield.
BT_UI_PALETTE = 3
#: 020-D §2's status-panel field layout, as BPI-001-D widened it. The panel's
#: interior is columns 14-30, SEVENTEEN wide: a NINE-character name and two
#: four-digit figures with no separator columns, because right-aligned figures
#: put the whitespace inside the number. The column the name gained came from
#: the command panel, which had five unused interior columns -- nothing was
#: taken from the figures. Row 23 is the HP/MP header, so member rows start at
#: BT_UI_ROW + 2.
#:
#: **THESE MIRROR `src/world/world.inc` AND DRIFTED ONCE.** The 020-C values
#: survived here after the ROM moved to the 020-D layout, and the symptom was
#: a numeric test reading one column left of the field and reporting the
#: suppression as broken. `HostBattlePanelMirror` now pins them.
#: 020-E's unified menu column: one cursor character plus a six-character
#: label at column 1 of the command panel. The column is whichever list the
#: current phase chooses from -- commands, or abilities.
# **F5-UI-001 WIDENED THE FIELD TO TEN AND THIS MIRROR IS EXACTLY THE SHAPE
# `HostBattlePanelMirror` EXISTS TO CATCH.** Cursor + six-character label +
# three-character resource cost. `test_the_menu_column_fits_the_budget` reads
# 6 * (10 + 4) = 84, which is EXACTLY Q_BUDGET_WORLD -- left at 7 it would
# have computed 66 and reported the column as comfortably inside a budget it
# now sits exactly on.
BT_MENU_COL, BT_MENU_LABEL, BT_MENU_COST = 1, 7, 3
BT_MENU_FIELD = BT_MENU_LABEL + BT_MENU_COST
#: The acting member's ready-position offset, toward the enemies.
BT_READY_OFFSET = 8
#: The battlefield cursor's sprite tile and the icon palette.
BT_TILE_IND_CURSOR, BT_TILE_IND_MARK = 240, 241
BT_F_MSG, BT_F_NAMES = 0x20, 0x40
#: **THE FORMATION-REPLACEMENT SIGNAL, 022-C interim review §1.** Bit 7 was
#: Candidate A's alternation bit and is free since the dispatcher was retired.
#: `bt_next_form` raises it and `bt_next_env` does not, which is how
#: `cb_initialize` tells "the combatants changed" from "the backdrop changed".
BT_F_NEWFORM = 0x80
#: The highlight glyph set: the same shapes one colour index over. 020-E.1 §2.
WTEXT_TILE_BASE, WTEXT_TILE_ALT_BASE = 128, 191
#: **`BT_SUB_SINGLE_ONLY` AND `BT_SUB_FIRST_ALLY` ARE GONE**, with the ROM
#: constants they mirrored. They named submenu ROWS -- row 3 is single-target
#: only, rows 2 and 3 target allies -- which was true of M2-D's four fixed
#: labels and is not a statement anyone can make about an authored, per-
#: character ability list. `ability_rows` and `submenu_row_matching` below
#: derive the equivalent from the generated tables, so a test asks "which row
#: of THIS character's list is group-targeted" instead of asserting a position.
#: Ability target modes, as `AB_TARGETS` orders them in the asset compiler.
TM_ONE_FOE, TM_ONE_ALLY, TM_SELF = 0, 1, 2
TM_ALL_FOES, TM_ALL_ALLIES, TM_RANDOM, TM_KO_ALLY = 3, 4, 5, 6
#: Ability kinds, as `AB_KINDS` orders them.
AK_PHYSICAL, AK_MAGICAL, AK_HEAL, AK_CLEANSE, AK_REVIVE = 0, 1, 2, 3, 4
#: Cost kinds, as `AB_COSTS` orders them.
CK_FREE, CK_MP, CK_HP, CK_LIMITED = 0, 1, 2, 3
#: The empty submenu row sentinel and the two built-in command ids.
AB_EMPTY, AB_BUILTIN_ATTACK, AB_BUILTIN_DEFEND = 0xFF, 254, 253

#: `act_flags`, mirroring `world.inc`. AF_PER_ENTRY is the set cleared at the
#: top of each entry, which is why a flag read after an action completes may
#: describe only the LAST entry.
AF_MISSED, AF_CRITICAL, AF_NEGATED, AF_REACTION = 0x01, 0x02, 0x04, 0x08
AF_APPLIED, AF_ALL_TARGET, AF_HEALING, AF_MSG_PENDING = 0x10, 0x20, 0x40, 0x80
BT_PANEL_NAME_COL, BT_PANEL_NAME_MAX = 14, 9
BT_PANEL_HP_COL, BT_PANEL_MP_COL = 23, 27
BT_PANEL_DIGITS = 4


def render_background(session, x0, y0, x1, y1):
    """Rasterise the PPU's BACKGROUND over a pixel rectangle, inclusive.

    -> {(x, y): palette_entry}, where the entry is the $3F00-$3F1F index the
    PPU would look up -- 0 for every quadrant's colour 0, since the hardware
    mirrors those onto the backdrop.

    **WHY THIS EXISTS.** 020-D §5 requires RENDERED-PIXEL evidence rather than
    correct nametable indices or internal state, and a correct index into a
    wrong tile is exactly the failure a nametable check cannot see. This reads
    the three things the PPU reads -- the nametable, the attribute table and
    the pattern table through the LIVE mapper banking -- and combines them the
    way the hardware does.

    It is a software rasterisation of PPU state, NOT an emulator's video
    output: it models no sprites, no scroll and no mid-frame register change.
    The battle scene has zero scroll and its enemies are background tiles, so
    for this subject those are not approximations. Say which it is when
    quoting it.
    """
    out = {}
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            tx, ty = x >> 3, y >> 3
            tile = session.nes.ppu.vram_read(NT_BASE + ty * 32 + tx)
            attr = session.nes.ppu.vram_read(
                NT_BASE + 0x3C0 + (ty // 4) * 8 + (tx // 4))
            quad = ((ty % 4) // 2) * 2 + ((tx % 4) // 2)
            pal = (attr >> (quad * 2)) & 3
            # THE PATTERN TABLE IS READ THROUGH THE LIVE MAPPER, which is
            # the point: `vram_read` below $2000 goes to `mapper.chr_read`, so
            # the bank the battle scene selected into R0 is the bank this sees.
            lo = session.nes.ppu.vram_read(tile * 16 + (y & 7))
            hi = session.nes.ppu.vram_read(tile * 16 + 8 + (y & 7))
            bit = 7 - (x & 7)
            c = ((lo >> bit) & 1) | (((hi >> bit) & 1) << 1)
            out[(x, y)] = 0 if c == 0 else pal * 4 + c
    return out


def render_background_colours(session, x0, y0, x1, y1):
    """The same rectangle as actual PPU palette VALUES ($00-$3F).

    Two different palette entries holding the same colour are the same pixel
    on screen, which is the distinction that made 020-C's enemies invisible.
    """
    ent = render_background(session, x0, y0, x1, y1)
    return {k: session.nes.ppu.vram_read(0x3F00 + v) & 0x3F
            for k, v in ent.items()}


def wtext_expected_alt(text):
    """The HIGHLIGHT glyph indices for a string -- 020-E.1 §2's yellow name.

    The same shapes one glyph set over, so a highlighted name and a plain one
    differ ONLY in tile index and share every attribute byte.
    """
    return [t - WTEXT_TILE_BASE + WTEXT_TILE_ALT_BASE
            for t in wtext_expected(text)]


def battle_tile_patterns():
    """{tile name: its eight rows}, from the authored `.battletiles` sheet.

    Read from the TEXT, so a test's notion of which cells share a pattern is
    independent of the compiler's interning.
    """
    b = battle_resources()
    path = REPO / "assets" / "world" / b["tile_sheet"]
    out, name, rows = {}, None, []
    for line in path.read_text().splitlines():
        t = line.strip()
        if t.startswith("tile "):
            if name is not None:
                out[name] = tuple(rows)
            name, rows = t[5:].strip(), []
        elif len(t) == 8 and set(t) <= set("0123."):
            # **`.` IS TRANSPARENT AND MUST NOT BE DROPPED.** Without it here
            # every enemy tile silently lost its clear rows, the remaining
            # rows shifted up, and a mask lookup returned the wrong pixel --
            # which reads as a compositing defect in the ROM.
            rows.append(t)
    if name is not None:
        out[name] = tuple(rows)
    return out


def composite_pattern(mask_rows, terrain_rows):
    """One cell of enemy artwork over one battlefield tile -> 8 rows.

    The independent expectation for a composited tile: the battlefield's own
    pixel wherever the mask is `.`, the enemy's everywhere else. Derived from
    the authored text, so it is not the compiler's answer read back.
    """
    return tuple(
        "".join(terrain_rows[y][x] if mask_rows[y][x] == "." else mask_rows[y][x]
                for x in range(8))
        for y in range(8))


def battle_scene_chr(gen=None):
    """The background CHR unit each (environment, formation) SCENE needs in R0.

    From the generated table, because packing scenes into windows is the
    compiler's decision and there is nothing else to compare the ROM against.
    Indexed `env * len(formations) + form`.
    """
    import re as _re
    m = _re.search(r"^bt_scene_chr:\n\s*\.byte ([0-9, ]+)",
                   _gen_file(gen), _re.M)
    assert m, "bt_scene_chr was not emitted"
    return [int(x) for x in m.group(1).split(",")]


def battlefield_grid(env):
    """An environment's authored grid: BT_FIELD_ROWS rows of BT_COLS codes.

    Read from the `.battlefield` TEXT, not from the generated include, so a
    test's expectation is independent of what the compiler emitted.
    """
    path = REPO / "assets" / "world" / env["grid"]
    rows = [ln for ln in path.read_text().splitlines()
            if ln and not ln.startswith("#") and len(ln) == BT_COLS]
    assert len(rows) >= BT_FIELD_ROWS, f"{path} has {len(rows)} grid rows"
    return rows[:BT_FIELD_ROWS]


def _gen_bytes(text, label):
    """The `.byte` rows following `label:`, up to the next label.

    Trailing `; comments` are stripped, because the generator annotates its
    count bytes and an unstripped row parses as a ValueError that says
    nothing about which table it came from.
    """
    import re as _re
    m = _re.search(rf"^{_re.escape(label)}:$", text, _re.M)
    assert m, f"the generated battle data has no {label}"
    out = []
    for line in text[m.end():].splitlines()[1:]:
        t = line.strip()
        if not t or t.startswith(";"):
            continue
        if not t.startswith(".byte"):
            break                       # the next label ends the run
        for v in t[5:].split(";")[0].split(","):
            out.append(int(v.strip(), 0))
    return out


#: The engine demonstration build's generated directory. A GAME build has
#: its own -- `build/generated-ch002c` for CH002-C -- and the two differ
#: wherever the resource trees do, which since EN001-B includes the enemy
#: artwork itself. Every helper below takes the directory so a game test can
#: read the tables its OWN ROM was built from; defaulting it keeps the ~40
#: engine call sites unchanged.
WORLD_BATTLE_GEN = BUILD / "generated"


def _gen_file(gen=None):
    """The generated battle DATA include -- the tables."""
    root = pathlib.Path(gen) if gen else WORLD_BATTLE_GEN
    return (root / "world_battle_data.inc").read_text()


def _gen_const(text, name):
    """-> the value of a `NAME = value` line, from either generated include.

    The constants and the tables are emitted to DIFFERENT files -- the
    constants so bank 5 can include them without pulling the tables into its
    object, the tables so only `battle.s` emits them -- so a lookup that found
    nothing in one must try the other rather than assert.
    """
    import re as _re
    for t in (text,
              (REPO / "build" / "generated" / "world_battle.inc").read_text()):
        m = _re.search(rf"^{_re.escape(name)}\s*=\s*(\S+)\s*$", t, _re.M)
        if m:
            return int(m.group(1).replace("$", "0x"), 0)
    raise AssertionError(f"neither generated include defines {name}")


def ability_tables(gen=None):
    """The authored ability set, one list per field, plus the per-character
    lists and the behaviour rule lists.

    -> dict of field name -> list, with `char` a list of per-character row
    lists and `behaviour` a list of [(weight, ability), ...].

    **READ FROM THE GENERATED SOURCE, NOT RESTATED HERE.** A test that spelled
    FLURRY's three hits or SPORE's 60% chance in Python would be a second
    definition of authored content, and the copy would be the one deciding
    whether the ROM was right.
    """
    t = _gen_file(gen)
    fields = ("kind", "power", "flat", "acc", "elem", "ckind", "camt",
              "cslot", "tmode", "hits", "sid", "schance", "sdur")
    out = {f: _gen_bytes(t, f"bt_abil_{f}") for f in fields}
    per = int(_gen_const(t, "AB_PER_CHARACTER"))
    flat = _gen_bytes(t, "bt_char_abil")
    out["char"] = [flat[i:i + per] for i in range(0, len(flat), per)]
    out["behaviour"] = []
    for i in range(int(_gen_const(t, "BT_BEHAV_COUNT"))):
        raw = _gen_bytes(t, f"bt_behav_{i}")
        n, body = raw[0], raw[1:]
        assert len(body) == n * 2, (
            f"behaviour {i} declares {n} rules and carries {len(body)} bytes")
        out["behaviour"].append(
            [(body[j], body[j + 1]) for j in range(0, len(body), 2)])
    return out


def ability_cost_tiles(gen=None):
    """-> ([3 tile indices per ability], [2 tile indices per nibble value]).

    **READ FROM THE GENERATED SOURCE, NOT RESTATED HERE.** 025-G renders the
    cost suffix at build time, so the ROM's rows must equal these bytes --
    with a limited-use row's two digits replaced by the LIVE count, which is
    the one thing build time cannot know. A test that spelled `4MP` out in
    Python would be a second definition of authored content.
    """
    t = _gen_file(gen)
    cost = _gen_bytes(t, "bt_abil_cost")
    dig = _gen_bytes(t, "bt_charge_digits")
    return ([cost[i:i + 3] for i in range(0, len(cost), 3)],
            [dig[i:i + 2] for i in range(0, len(dig), 2)])


def resonance_tables(gen=None):
    """-> {"mbase": [...], "react": [...], "rbonus": [...], "tile": [...]}

    **READ FROM THE GENERATED SOURCE, NOT RESTATED HERE**, for the reason
    `ability_cost_tiles` is: these are authored content and a Python copy would
    be a second definition of it. `tile` is indexed by ELEMENT, which is what
    `cb_mark` holds, and a zero means that element carries no sigil -- only
    reachable for element 0, `none`, because the compiler refuses an applied
    element with no artwork and artwork for an element nothing applies.
    """
    t = _gen_file(gen)
    return {"mbase": _gen_bytes(t, "bt_abil_mbase"),
            "react": _gen_bytes(t, "bt_abil_react"),
            "rbonus": _gen_bytes(t, "bt_abil_rbonus"),
            "tile": _gen_bytes(t, "bt_mark_tile")}


def ability_menu_position(aid, char, gen=None):
    """-> (category, row) of one ability in one character's SPLIT menu.

    **F6-UI-001 MADE A ROW NUMBER MEANINGLESS ON ITS OWN.** MAGIC and SKILL are
    separate compacted lists now, so `rows.index(name)` over the authored list
    names a position in neither of them -- a caller needs the command too. The
    answer is read from the generated split, which is the compiler's, so no
    test carries a copy of the classification rule. -> None if the character
    does not have the ability.
    """
    t = _gen_file(gen)
    split = _gen_bytes(t, "bt_char_abil_cat")
    per = int(_gen_const(t, "AB_PER_CHARACTER"))
    #: **THE CATEGORY COUNT CANNOT BE DERIVED FROM THE TWO TABLES** -- both
    #: scale with it -- so it is read from the generated constant, which is the
    #: compiler's own figure.
    cats = int(_gen_const(t, "AB_CAT_COUNT"))
    for cat in range(cats):
        base = (char * cats + cat) * per
        block = split[base:base + per]
        if aid in block:
            return cat, block.index(aid)
    return None


def ability_at_menu_position(char, pos, gen=None):
    """-> the ability id at `(category, row)` of `char`'s split menu.

    The inverse of `ability_menu_position`, and the ONE place the layout
    arithmetic appears on this side: a test that needs the ability a row will
    commit must not recompute `(char * AB_CAT_COUNT + cat) * AB_PER_CHARACTER`
    itself. -> AB_EMPTY for a row the category does not have.
    """
    t = _gen_file(gen)
    split = _gen_bytes(t, "bt_char_abil_cat")
    per = int(_gen_const(t, "AB_PER_CHARACTER"))
    cats = int(_gen_const(t, "AB_CAT_COUNT"))
    cat, row = pos
    return split[(char * cats + cat) * per + row]


def battle_cast_row(s, row, cat=0):
    """Drive the command menu: a category -> the ability list -> row -> confirm.

    **ONE DEFINITION, BECAUSE TWO SUITES NEED IT.** The engine battle suite and
    the Celestina game suite both drive ability casts, and a second copy of a
    menu walk is how `tile_path`, `bench_labels` and the palette oracle each
    went wrong. **THE ROW IS A POSITION IN ONE CATEGORY'S LIST, NOT IN THE
    AUTHORED ONE** -- F6-UI-001 split MAGIC and SKILL, so a row number alone
    names a position in neither. Callers get both from
    `ability_menu_position`, never from a literal.
    """
    # **THE CURSOR IS WALKED HOME FIRST, BECAUSE `bt_cmd` IS NOT RESET
    # BETWEEN ACTORS.** A previous cast leaves it on MAGIC, so a second call
    # that assumed ATTACK moved it to SKILL and the presses then navigated the
    # COMMAND column instead of the ability list. Measured in the game suite:
    # the follow-up resolved as DEFEND, `act_flags` 128 and the message line
    # reading `DEFENDING`, while the mark stood untouched -- which reads as a
    # reaction that did not fire. Two presses make the helper self-contained.
    if s.u8("bt_phase") == BT_PHASE["SUBMENU"]:
        s.chord(BUTTON_B)                   # back out of a list left open
    # **THE COMMAND IS REACHED BY IDENTITY, NOT BY PRESS COUNT.** 026-G-R1
    # omits a category the acting character has none of, so the row that used
    # to be SKILL may now be DEFEND; `battle_open_category` walks until
    # `bt_cmd` IS the category and says so if the character cannot choose it.
    # A caller that has already derived a `(category, row)` from the authored
    # tables cannot be in that position, which is why this asserts.
    assert battle_open_category(s, cat), (
        f"the acting character cannot choose command {BT_CMD['MAGIC'] + cat}, "
        f"so the position this was given cannot be reached -- derive it with "
        f"`ability_menu_position`, which returns None for a category the "
        f"character does not have")
    for _ in range(row):
        s.chord(BUTTON_DOWN)
    s.chord(BUTTON_A)                       # choose -> targeting
    s.chord(BUTTON_A)                       # confirm


def battle_answer_with_attack(s):
    """Answer an owned turn with ATTACK, walking the command cursor home first.

    **`confirm_owned_turn` ONLY WORKS WHILE THE CURSOR IS ON ATTACK, AND
    `bt_cmd` IS NOT RESET BETWEEN ACTORS.** After `battle_cast_row` has
    selected MAGIC the next actor's A press opens the ABILITY LIST -- phase
    SUBMENU, which the helper refuses -- so the turn is never consumed and the
    same actor owns it for ever. Measured: twelve consecutive turns at
    `bt_phase=3`, `cb_turn=$42`, `bt_cmd=1`, whole party alive.
    """
    if s.u8("bt_phase") == BT_PHASE["SUBMENU"]:
        s.chord(BUTTON_B)
    for _ in range(8):
        if s.u8("bt_cmd") == 0:
            break
        s.chord(BUTTON_UP)
    return confirm_owned_turn(s)


def ability_names(gen=None):
    """-> {ability id: NAME}, from the generated label table."""
    import re
    t = _gen_file(gen)
    body = t[t.index("bt_abil_name:"):]
    out, i = {}, 0
    for line in body.splitlines()[1:]:
        m = re.search(r'\.byte\s+"([^"]*)"', line)
        if not m:
            break
        out[i] = m.group(1).strip()
        i += 1
    return out


def ability_category_tables(gen=None):
    """-> (split lists, counts) for the per-command submenu.

    `split[(char * AB_CAT_COUNT + cat) * AB_PER_CHARACTER + row]` is the
    ability id, AB_EMPTY padded; `counts[char * AB_CAT_COUNT + cat]` is how
    many rows that (character, category) has. **READ FROM THE GENERATED
    SOURCE**, because the split is the asset compiler's and a Python copy of
    the classification rule would be a second definition of it.
    """
    t = _gen_file(gen)
    return (_gen_bytes(t, "bt_char_abil_cat"),
            _gen_bytes(t, "bt_char_cat_count"))


def battle_menu_rows(s, width=BT_MENU_FIELD):
    """-> the six command/ability column rows, decoded from the NAMETABLE."""
    return ["".join(wtext_decode(s.nt_byte(BT_MENU_COL + c, BT_UI_ROW + 1 + r))
                    for c in range(width)).rstrip()
            for r in range(BT_CMD_COUNT)]


def enemy_experience(gen=None):
    """027-D -> the authored victory reward per enemy definition."""
    return _gen_bytes(_gen_file(gen), "bt_edef_xp")


def formation_noflee(gen=None):
    """027-B -> per formation, non-zero when escaping it is refused."""
    return _gen_bytes(_gen_file(gen), "bt_form_noflee")


def acknowledge_victory(s, limit=600):
    """Press A on a published victory and wait for the scene to release.

    **A VICTORY NO LONGER RETURNS BY ITSELF, AND THAT IS F7-PRES-004.** The
    results stay up until the player acknowledges them, so every oracle that
    used to wait for an automatic release needs this one press -- and there is
    exactly ONE definition of it, because four copies of "press A and wait" is
    how a gesture comes to be spelled four different ways.

    It asserts BOTH halves: the scene must still be open when called -- a
    victory that left on its own would make the press meaningless -- and it
    must release once acknowledged.

    -> the number of frames the release took.
    """
    assert s.u8("cb_outcome"), (
        "acknowledge_victory was called with no outcome published")
    assert s.u8("bt_phase") != BT_PHASE["OFF"], (
        "the scene had already returned to exploration without the player "
        "acknowledging the results, which F7-PRES-004 forbids")
    s.chord(BUTTON_A)
    for i in range(limit):
        s.nes.run_frames(1)
        if s.u8("bt_phase") == BT_PHASE["OFF"]:
            return i
    raise AssertionError(
        f"the scene did not return to exploration within {limit} frames of "
        f"the victory being acknowledged (phase {s.u8('bt_phase')})")


def battle_drive_to_victory(s, limit=24):
    """Drive the battle to a natural victory, authentically answering turns.

    **THE ENEMIES ARE REDUCED TO ONE HP, NOT KILLED.** Injecting `cb_flags`
    directly would defeat them OUTSIDE an action, and `cb_terminal` runs from
    `do_retire` -- so nothing would retire, nothing would evaluate, and the
    test would report a working engine as broken. Measured: with every enemy
    dead by injection the next A press reads `NO TARGET`, because there is no
    legal target left to confirm. One HP each lets an ordinary ATTACK finish
    one per action, through the whole committed-action path.

    -> the message lines rendered along the way, IN ORDER and without
       consecutive duplicates. **ORDER MATTERS AND A SET LOSES IT**: the
       terminal announcement must come AFTER the final action's own outcome
       line, and the rejected per-entry evaluation publishes it mid-action.
    """
    seen = []
    for _ in range(limit):
        # **THE OUTCOME IS CHECKED BEFORE THE WAIT, NOT AFTER IT.** 027-R2
        # holds the terminal evaluation until the death dissolve finishes, so
        # the frame the inner loop settles on is one or two frames BEFORE the
        # publication -- and asking for another turn in that window meets a
        # scene that is already leaving: `bt_phase` 0, `cb_turn` 0x00, which
        # reads as a scheduler stall.
        if s.u8("cb_outcome"):
            break
        s.wait_for_a_turn(limit=300)
        if s.u8("cb_outcome"):
            break
        for i in range(CB_ENEMY_BASE, CB_MAX):
            if s.u8("cb_flags", i) & CB_F_LIVE:
                s.nes.cpu_write(s.addr("cb_hp_lo") + i, 1)
                s.nes.cpu_write(s.addr("cb_hp_hi") + i, 0)
        battle_answer_with_attack(s)
        # **"SETTLED" MUST MEAN "AFTER AN ACTION", NOT "BEFORE ONE".** The
        # answer's own presses consume frames, so the state can already be
        # idle on the first sample -- measured, alternate iterations exiting
        # at +0 having driven nothing, which burnt half the loop's budget and
        # left the battle unfinished. The window waits for the action to
        # START before it will accept that the action has finished.
        started = False
        for _ in range(360):
            s.nes.run_frames(1)
            m = battle_message_line(s)
            if m and (not seen or seen[-1] != m):
                seen.append(m)
            if s.u8("cb_outcome"):
                break
            if s.u8("act_stage") != 0 or s.u8("bt_phase") == BT_PHASE["ANIM"]:
                started = True
            if not started:
                continue
            # **"THE ACTION IS OVER" NOW INCLUDES ITS PRESENTATION.**
            # 027-R2's death dissolve runs with `act_stage` 0 and the reading
            # hold expired, so this test became true 32 frames before the
            # creature had finished going -- the helper then asked for
            # another turn, the scheduler was holding the enemy turn for the
            # dissolve, the battle concluded underneath it and
            # `wait_for_a_turn` raised with `bt_phase` 0. That reads as a
            # scheduler stall and is a harness premise that expired.
            if (s.u8("act_stage") == 0 and s.u8("bt_timer") == 0
                    and s.u8("anm_kind") == 0):
                # **SIX FRAMES WAS NOT ENOUGH ONCE THE EVALUATION WAS
                # HELD.** The terminal evaluation runs at `act_stage == 0`
                # and 027-R3 holds it behind the reading interval and the
                # dissolve, so the publication can land after this window --
                # and the drive then asked for another turn, whose A press
                # was consumed as the ACKNOWLEDGEMENT. Measured: the scene at
                # phase 0 with `cb_outcome` reading 0 from reclaimed
                # exploration memory, which looks like a battle that never
                # concluded. The window now covers the whole presentation.
                for _ in range(BT_DEATH_HOLD + BT_DEATH_FRAMES + 40):
                    s.nes.run_frames(1)
                    m = battle_message_line(s)
                    if m and (not seen or seen[-1] != m):
                        seen.append(m)
                    if s.u8("cb_outcome"):
                        break
                break
        if s.u8("cb_outcome"):
            # **IT RETURNS INSIDE THE READING HOLD, AND THAT IS NOT A
            # CONVENIENCE.** The concluded scene leaves by itself and
            # `load_scene` RECLAIMS the overlay -- the combat model, the
            # reward and `cb_flags` all become attribute data. Measured: the
            # reward read 16 inside the hold and 0 a hundred and twenty frames
            # later, which looked like a second evaluation zeroing it. Any
            # caller that wants to read combat state must do so HERE.
            #
            # `cb_conclude` re-arms `bt_timer`, so there is a full hold to
            # work in; a few frames are run first because `put_label` QUEUES
            # its write and the line appears a frame or two later.
            for _ in range(8):
                s.nes.run_frames(1)
                m = battle_message_line(s)
                if m and (not seen or seen[-1] != m):
                    seen.append(m)
            break
    return seen


def command_tables(gen=None):
    """026-G-R1 -> the four per-character command blocks, as lists of lists.

    Each is `BT_CMD_COUNT + 2` bytes per character:

        cmds[char][row]  the command that row shows, BT_CMD_NONE past the end
                         (and `[BT_CMD_COUNT]` is how many rows there are)
        row[char][cmd]   the row it occupies, BT_CMD_NONE when it is omitted
        next[char][cmd]  the selectable command below it, wrapping
        prev[char][cmd]  the selectable command above it, wrapping

    **READ FROM THE GENERATED SOURCE**, because the visibility is the asset
    compiler's -- derived from `bt_char_cat_count` -- and a Python copy of the
    derivation would be a second definition of it. `HostCommandVisibility`
    re-derives it from the counts to check the compiler, which is a different
    claim and deliberately a separate one.
    """
    t = _gen_file(gen)
    stride = BT_CMD_COUNT + 2
    out = []
    for label in ("bt_char_cmds", "bt_char_cmd_row",
                  "bt_char_cmd_next", "bt_char_cmd_prev"):
        flat = _gen_bytes(t, label)
        out.append([flat[i:i + stride] for i in range(0, len(flat), stride)])
    return tuple(out)


def character_commands(char, gen=None):
    """-> the command ids `char` can choose, in the order the menu shows them."""
    cmds = command_tables(gen)[0][char]
    return [c for c in cmds[:BT_CMD_COUNT] if c != BT_CMD_NONE]


def battle_move_to_command(s, cmd, limit=8):
    """Walk the command cursor onto `cmd`, authentically. -> True if it landed.

    **COUNTING DOWN PRESSES STOPPED WORKING AT 026-G-R1.** The menu is
    compacted: a character with no skills is not offered SKILL, so DEFEND sits
    where SKILL used to and "press DOWN twice" reaches a different command. The
    cursor is walked until `bt_cmd` IS the wanted command instead, which is
    what `battle_answer_with_attack` has always done for ATTACK -- and it
    returns False rather than asserting, because "this character cannot choose
    that command" is now a legitimate answer a caller may want to skip on.
    """
    if s.u8("bt_phase") == BT_PHASE["SUBMENU"]:
        s.chord(BUTTON_B)
    for _ in range(limit):
        if s.u8("bt_cmd") == cmd:
            return True
        s.chord(BUTTON_DOWN)
    return s.u8("bt_cmd") == cmd


def battle_open_category(s, cat):
    """Open MAGIC (0) or SKILL (1) from the command menu, authentically.

    -> True if the list opened. False means the acting character has no
    ability of that category, so 026-G-R1 omits the command entirely and there
    is nothing to open -- a caller that needs the list must say so itself.
    """
    if not battle_move_to_command(s, BT_CMD["MAGIC"] + cat):
        return False
    s.chord(BUTTON_A)
    s.nes.run_frames(20)
    return True


def battle_message_line(s, width=16):
    """-> the battle message line as text, decoded from the NAMETABLE.

    `put_label` writes at `BT_MSG_ROW + 1`, column 1. Reading the rendered
    tiles rather than the state is the point: a flag that is set and never read
    is invisible to every test that reads the variable.
    """
    row = BT_MSG_ROW + 1
    return "".join(wtext_decode(s.nt_byte(1 + i, row))
                   for i in range(width)).rstrip()


def mark_placement_peak():
    """-> the per-scanline sprite peak the ASSET COMPILER proved.

    Re-derived by running the validator, not restated: the runtime oracle and
    the compile-time proof must be independent derivations of one number, and a
    literal here would make them the same derivation twice.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "gw_peak", REPO / "tools" / "gen_world_assets.py")
    gw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gw)
    root = REPO / "assets" / "world"
    return gw.validate_battle(gw.load_battle(root), root)["_mark_placement"][
        "peak"]


def mark_sigil_tiles(gen=None):
    """-> the set of sprite tile indices that are Resonance sigils."""
    return {t for t in resonance_tables(gen)["tile"] if t}


def ability_rows(char_id):
    """-> the ability ids in character `char_id`'s submenu, AB_EMPTY padded."""
    return ability_tables()["char"][char_id]


def submenu_row_matching(char_id, predicate):
    """-> `(category, row)` for the first ability of `char_id` satisfying
    `predicate(ability_id, tables)`, or None.

    The replacement for asserting a row POSITION. A test that needs a
    group-targeted ability asks for one; if the authored list stops carrying
    one, the test fails with "no such row" rather than silently exercising a
    different ability.

    **IT RETURNS A PAIR AS OF F6-UI-001**, because a row number alone no
    longer names a menu entry: MAGIC and SKILL are separate compacted lists
    and the same row exists in both. The authored list is still what is
    SEARCHED -- the predicate sees every ability the character has, whatever
    command it now lives under -- and `ability_menu_position` turns the answer
    into the two presses that reach it.
    """
    t = ability_tables()
    for aid in t["char"][char_id]:
        if aid != AB_EMPTY and predicate(aid, t):
            return ability_menu_position(aid, char_id)
    return None


def battle_effect_tiles():
    """-> {shape name: [tile index per frame]}, READ FROM THE GENERATED SOURCE.

    **BPI-002.** `BT_TILE_IND_CURSOR` and `BT_TILE_IND_MARK` above are spelled
    as literals and have been since 020-E, which is survivable because they are
    the FIRST two icons and nothing can shift them. The effect frames are not:
    they sit after the indicators and before the Resonance sigils, so any new
    indicator moves all nine. Reading them is the difference between a test
    that fails when the sheet changes and one that quietly watches the wrong
    tiles.
    """
    import re as _re
    text = (REPO / "build" / "generated" / "world_battle.inc").read_text()
    found = {}
    for m in _re.finditer(r"^BT_TILE_FX_([A-Z]+)_(\d+)\s*=\s*(\d+)\s*$",
                          text, _re.M):
        found.setdefault(m.group(1).lower(), {})[int(m.group(2))] = \
            int(m.group(3))
    assert found, "the generated include names no effect frames"
    return {shape: [frames[i] for i in sorted(frames)]
            for shape, frames in found.items()}


def battle_effect_sprites(session, tiles=None):
    """-> the LIVE OAM entries drawing an effect frame, as `live_sprites` dicts.

    Filtered on `live_sprites` rather than on raw OAM so a parked entry at
    y >= $EF is not counted: `ms_init` parks every slot and an effect that has
    finished leaves its tile index behind in a parked slot.
    """
    if tiles is None:
        tiles = battle_effect_tiles()
    want = {t for frames in tiles.values() for t in frames}
    return [s for s in session.live_sprites() if s["tile"] in want]


def battle_effect_families():
    """-> {family name without the BT_FX_ prefix: index}, from the generated
    constants. A test that spelled "family 2 is single-target magic" would be
    a second definition of `BT_FX_TABLE`."""
    import re as _re
    text = (REPO / "build" / "generated" / "world_battle.inc").read_text()
    skip = {"FAMILIES", "CELLS_MAX", "SHEET_TILES"}
    out = {m.group(1): int(m.group(2))
           for m in _re.finditer(r"^BT_FX_([A-Z_]+)\s*=\s*(\d+)\s*$",
                                 text, _re.M)
           if m.group(1) not in skip}
    assert out, "the generated include names no presentation families"
    return out


def battle_effect_palettes():
    """-> the sprite palette per ELEMENT index, read from `bt_fx_elem_pal`.

    BPI05's elemental distinction lives in this table and nowhere else, so an
    oracle that checked a literal would be checking its own copy.
    """
    text = (REPO / "build" / "generated"
            / "world_battle_data.inc").read_text()
    row = text.split("bt_fx_elem_pal:")[1].split("\n")[1]
    return [int(v) for v in row.split(".byte")[1].split(",")]


def battle_effect_layout(family):
    """-> [(dx, dy), ...] for one family, from the PACKED layout and its
    offset table. `dx`/`dy` are signed; the tables hold them as bytes."""
    text = (REPO / "build" / "generated"
            / "world_battle_data.inc").read_text()

    def table(name):
        row = text.split(name + ":")[1].split("\n")[1]
        return [int(v) for v in row.split(".byte")[1].split(",")]

    off = table("bt_fx_off")
    flat = table("bt_fx_layout")
    cells = table("bt_fx_cells")[family]
    base = off[family]
    pairs = []
    for i in range(cells):
        dx, dy = flat[base + i * 2], flat[base + i * 2 + 1]
        pairs.append((dx - 256 if dx > 127 else dx,
                      dy - 256 if dy > 127 else dy))
    return pairs


def battle_scene_tables(gen=None):
    """024-E-R2 §B: everything the enemy animation's oracle needs.

    -> (scene, env_tiles, ranges) where

        scene[(env, form)]  the composited (col, row, tile) triples, in the
                            order the ROM walks them;
        env_tiles[env]      the battlefield's own nametable, row-major, which
                            is what a BLANKED cell must hold;
        ranges[form]        per enemy, (first cell index, cell count).

    **ONE DEFINITION, because `tools/measure_enemy_animation.py` needs the
    same three.** A second copy of the range arithmetic is exactly the shape
    this project has been bitten by four times -- the palette oracle,
    `tile_path`, `bench_labels` and the modulo ladder -- and the range table
    is the piece a wrong answer would make invisible, because a wrong first
    cell still classifies every tile it looks at as plausible.

    From the GENERATED include rather than the authored JSON: the subject is
    where the compiler put each enemy inside the list it also emitted, so
    there is nothing else to compare the ROM against. The authored expectation
    is `battle_tile_patterns` and `battlefield_grid`, which other tests use.
    """
    import re as _re
    t = _gen_file(gen)
    envs = len(_re.findall(r"^bt_env_tiles_\d+:$", t, _re.M))
    forms = len(_re.findall(r"^bt_form_cursor_\d+:$", t, _re.M))
    env_tiles = [_gen_bytes(t, f"bt_env_tiles_{e}") for e in range(envs)]
    scene = {}
    for e in range(envs):
        for f in range(forms):
            raw = _gen_bytes(t, f"bt_scene_tiles_{e}_{f}")
            n, body = raw[0], raw[1:]
            assert len(body) == n * 3, (
                f"scene {e}/{f} declares {n} cells and carries {len(body)} "
                f"bytes")
            scene[(e, f)] = [tuple(body[i:i + 3])
                             for i in range(0, len(body), 3)]
    ranges = {}
    for f in range(forms):
        raw = _gen_bytes(t, f"bt_form_cursor_{f}")
        count = raw[0]
        rng = raw[1 + count * 2:]
        assert len(rng) == count * 3, (
            f"formation {f} carries {len(rng)} range bytes for {count} "
            f"enemies")
        # The emitted offset is in BYTES from the list's start, the leading
        # count byte included, so the first cell's index is (offset - 1) / 3.
        ranges[f] = [(((rng[i] | (rng[i + 1] << 8)) - 1) // 3, rng[i + 2])
                     for i in range(0, len(rng), 3)]
    return scene, env_tiles, ranges


def battle_enemy_states(session, scene, env_tiles, ranges, env, form):
    """Per enemy of the loaded formation, what the nametable shows.

    'C' every composited cell is its own tile, 'B' every one holds the
    battlefield's tile underneath it, '~' a mix -- a paint in progress, which
    the WARDEN and the COLOSSUS legitimately show for one frame at each edge
    -- and '?' a tile that is NEITHER, which is what a torn run would leave.
    """
    cells = scene[(env, form)]
    out = []
    for first, n in ranges[form]:
        seen = set()
        for col, row, tile in cells[first:first + n]:
            got = session.nes.ppu.vram_read(NT_BASE + row * BT_COLS + col)
            seen.add("C" if got == tile
                     else "B" if got == env_tiles[env][row * BT_COLS + col]
                     else "?")
        out.append("C" if not seen else
                   "C" if seen == {"C"} else
                   "B" if seen == {"B"} else
                   "?" if "?" in seen else "~")
    return out
BT_SEP_ROW, BT_MSG_ROW, BT_UI_ROW = 18, 19, 22
BT_SUB_COUNT = 4                 # mirrors world.inc
BT_CMD_COL, BT_STATUS_COL = 1, 15
#: 16 x 24, six native sprites -- the approved battle character size.
BT_SPRITE_W, BT_SPRITE_H, BT_SPRITE_TILES = 16, 24, 6
#: CHR units the scene maps into R0 (background pair) and R2 (sprites).
BT_CHR_BG_UNIT, BT_CHR_SPR_UNIT = 14, 16
#: What world_configure_banks restores on return.
WORLD_SPR_CHR_UNIT = 4


# ===========================================================================
# M2-F.1: THE COMBATANT MODEL
#
# **THESE MIRROR `world.inc` AND A HOST TEST PINS THEM.** `HostBattlePanelMirror`
# exists because support's panel columns kept 020-C's layout after the ROM
# moved, and a numeric test then read one column left of the field and
# reported correct behaviour as broken. The same hazard applies to every
# constant below, so `HostCombatConstantMirror` asserts each against
# `world.inc`.
# ---------------------------------------------------------------------------

#: Eight combatants: slots 0-3 the party in party-slot order, 4-7 the enemy
#: instances in formation-member order. The split is FIXED and low-party, so
#: a party index needs no adjustment.
CB_MAX, CB_PARTY_BASE, CB_ENEMY_BASE, CB_ENEMY_MAX = 8, 0, 4, 4

#: `cb_turn`'s packed stage nibble -- `world.inc`'s `CB_STAGE_*`. ACTIVE is
#: the one the fixed-bank dispatch compares against and the one a readiness
#: check needs: below it the scheduler owns the frame and ordinary input is
#: refused.
CB_STAGE_INIT, CB_STAGE_ROLL = 0x00, 0x10
CB_STAGE_SORT, CB_STAGE_SELECT, CB_STAGE_ACTIVE = 0x20, 0x30, 0x40

#: The empty-slot and no-mark sentinels. **BOTH ARE $FF AND NEITHER IS ZERO**,
#: for the reason PTY_EMPTY and ENT_FREE are: a power-on fill of $FF reads as
#: "empty" rather than as a plausible combatant, and zero is slot 0 / enemy 0.
CB_EMPTY, CB_NO_MARK = 0xFF, 0xFF

CB_F_LIVE, CB_F_ENEMY, CB_F_ALIVE, CB_F_DEFEND = 0x01, 0x02, 0x04, 0x08
CB_F_ACTED, CB_F_FLED, CB_F_ROW_BACK, CB_F_REVIVED = 0x10, 0x20, 0x40, 0x80

#: The combat RNG's fixed 32-bit seed, LOW BYTE FIRST as `rng_state` holds it.
#: Fixed because M2-F.1 has no entropy source it is entitled to use, and
#: non-zero because a zero LFSR state is a fixed point.
CB_RNG_SEED = (0x7B, 0xA1, 0x9E, 0x2C)

#: The twenty per-combatant arrays, as the addendum §6 ledger names them.
CB_ARRAYS = (
    "cb_id", "cb_flags", "cb_hp_lo", "cb_hp_hi", "cb_eatk", "cb_edef",
    "cb_eagi", "cb_emag", "cb_eres", "cb_elck", "cb_init", "cb_tie",
    "cb_st_incap", "cb_st_speed", "cb_st_pois_sil", "cb_st_blind",
    "cb_mark", "cb_mark_meta", "cb_ai", "cb_limit",
)

#: The six effective combat statistics, paired with the persistent party array
#: each is derived from. **DERIVED, NOT COPIED BACK**: `pty_*` stays the
#: source of truth and the snapshot dies with the scene.
CB_STAT_FROM_PARTY = (
    ("cb_eatk", "pty_atk"), ("cb_edef", "pty_def"), ("cb_eagi", "pty_agi"),
    ("cb_emag", "pty_mag"), ("cb_eres", "pty_res"), ("cb_elck", "pty_lck"),
)

#: The six statistics paired with the enemy definition table each comes from.
CB_STAT_FROM_EDEF = (
    ("cb_eatk", "attack"), ("cb_edef", "defense"), ("cb_eagi", "agility"),
    ("cb_emag", "magic"), ("cb_eres", "resistance"), ("cb_elck", "luck"),
)

#: The scene overlay, which the model lies inside.
BOV_BASE_ADDR, BOV_SIZE = 0x04A2, 288
#: The model's own extent inside it: 235 bytes, 53 spare.
CBV_SIZE, CBV_SPARE = 248, 40   # 027-D drew 2 of the protected reserve


def enemy_definitions(root=None):
    """-> [(name, combat_dict)] in AUTHORED ORDER, from battle.json.

    THE INDEPENDENT EXPECTATION. The order is the ROM's meaning -- `cb_id`
    holds an index into `bt_edef_*` -- so it is read from the resource rather
    than from the generated table the ROM was built from.
    """
    b = battle_resources(root)
    return [(e["name"], e["combat"]) for e in b["enemies"]]


def formation_roster(form, root=None):
    """-> the four enemy definition indices of formation `form`, $FF padded.

    Derived from the authored formation members and the authored enemy order,
    not read from `bt_form_edef`: asking the build what it emitted and
    checking it against the build would pass whatever it did.
    """
    b = battle_resources(root)
    order = [e["name"] for e in b["enemies"]]
    row = [order.index(m["enemy"]) for m in b["formations"][form]["members"]]
    return row + [CB_EMPTY] * (CB_ENEMY_MAX - len(row))


def battle_resources(root=None):
    """THE INDEPENDENT EXPECTATION: the authored battle set, from its JSON.

    Read from `assets/world/battle/*.json` -- the content the asset compiler
    consumed -- and NOT from the generated include and NOT from the ROM.
    """
    root = pathlib.Path(root or (REPO / "assets" / "world"))
    files = sorted((root / "battle").glob("*.json"))
    if len(files) != 1:
        raise AssertionError(f"{root}/battle holds {len(files)} sets; exactly "
                             f"one is compiled")
    return json.loads(files[0].read_text())


class BattleSession(WorldSession):
    """A production session that can enter and leave the battle scene.

    THE PRODUCTION ROM, NOT A FIXTURE. The battle scene IS production code --
    §4 puts it in a switchable bank of the shipped ROM -- so there is no
    battle fixture to boot. What a test drives is the demonstration gesture.
    """

    #: SELECT HELD + A. §5's deliberate trigger, and it is free: A alone is an
    #: interaction, B + A cycles the map, and SELECT's own handler needs a NEW
    #: SELECT press rather than a held one.
    BATTLE_ENTER = BUTTON_SELECT | BUTTON_A
    #: START, inside the battle. §9's explicit demonstration exit.
    BATTLE_EXIT = BUTTON_START

    def chord(self, mask, limit=180):
        """Press a chord and wait for the ROM to see it AND see it released.

        NOT A FIXED FRAME COUNT. `input_poll` runs in the NMI, which is OFF
        during a forced-blank scene load, so `pad1` keeps its stale value
        across one -- and a press that did not wait for the pad to clear
        would have its successor mistake the stale value for its own. The
        same trap `H.selectMap` records.
        """
        self.nes.set_buttons(0, mask)
        for _ in range(limit):
            self.nes.run_frames(1)
            if self.u8("pad1") != 0:
                break
        else:
            raise AssertionError(f"the ROM never observed the press {mask:#04x}")
        self.nes.set_buttons(0, 0)
        for _ in range(limit):
            self.nes.run_frames(1)
            if self.u8("pad1") == 0:
                break
        else:
            raise AssertionError("the pad never read clear after the press")

    def in_battle(self):
        return self.u8("bt_phase") != BT_PHASE["OFF"]

    def marks(self):
        """-> [(mark type, creator, round, pending)] for all eight combatants.

        **DECODED HERE RATHER THAN THROUGH ANY ROUTINE THAT WRITES THE
        FIELDS.** A reader that shared an accessor with the writer could not
        distinguish a correct value from a consistently wrong address -- the
        reason `PartySession.field` bypasses `party_get` too.

        `cb_mark_meta` is packed: creator in bits 0-2, the round of
        application modulo 4 in bits 3-4, and the transient
        application-pending flag in bit 7. The packing is what makes creator
        identity cost no RAM; see `src/world/combat_reso.s`.
        """
        out = []
        for i in range(CB_MAX):
            v = self.u8("cb_mark_meta", i)
            out.append((self.u8("cb_mark", i), v & 0x07,
                        (v >> 3) & 0x03, bool(v & 0x80)))
        return out

    def enter_battle(self, limit=240):
        """-> the frame count the first composed battle frame was reached on."""
        assert not self.in_battle(), "already in a battle"
        self.chord(self.BATTLE_ENTER)
        for i in range(limit):
            self.nes.run_frames(1)
            if self.in_battle() and self.u8("ppu_mask") != 0 \
                    and self.u8("fade_level") == 0:
                # **SETTLE FOR A COMPOSITION TO REACH OAM.** Rendering being
                # on is not the same as a composed frame being published: the
                # scene's sprites are composed by `bt_update` and uploaded by
                # the NEXT NMI, so returning the instant the mask is non-zero
                # left OAM still holding the parked entries `ms_init` wrote.
                # Six tests read zero sprites because of it.
                self.nes.run_frames(4)
                return i
        raise AssertionError(
            f"no battle frame became visible within {limit} frames "
            f"(phase={self.u8('bt_phase')} mask={self.u8('ppu_mask')} "
            f"fade={self.u8('fade_level')})")

    def wait_for_a_turn(self, limit=240):
        """Wait until a scheduled party actor owns an interactive phase.

        **A COMPOSED BATTLE IS NOT YET A BATTLE THAT ACCEPTS INPUT**, and
        M2-F.2 is where those two became different states. The scheduler
        initializes the round, draws initiative, sorts the order and selects
        an actor over the first several frames; until one is published,
        `cb_sync_actor` refuses ordinary command input, so a press made on the
        frame the scene becomes visible does nothing at all.

        Measured on the production candidate: `act_actor` was `$FF` for six
        frames after the scene became visible and became 3 on the seventh.
        Thirty inherited battle and combat tests pressed inside that window
        and read an unchanged interface.

        **IT IS DELIBERATELY NOT CALLED FROM `enter_battle`, AND THAT WAS
        TRIED.** Putting it there fixed the inherited INPUT tests and broke the
        inherited INITIALIZATION tests, which legitimately examine the model in
        its just-established state: by the time a turn is owned the scheduler
        has drawn initiative, built the order and published an actor, so
        `cb_init`, `cb_tie`, `cb_order` and `rng_state` have all moved on.
        Both sets are right about their own subject and one readiness
        definition cannot serve them, which is precisely why 022-E.2 §13.1
        requires the conflict submitted rather than patched.

        Callers that need an owned turn ask for one.

        -> the frames waited. Raises if no actor is ever published, because a
        silent return would put every caller back inside the window.
        """
        if "cb_turn" not in self.sym:
            return 0                      # a build with no scheduler
        for i in range(limit):
            actor = self.u8("act_actor")
            if (actor < CB_ENEMY_BASE
                    and self.u8("cb_turn") & 0xF0 == CB_STAGE_ACTIVE
                    and self.u8("bt_phase") in (BT_PHASE["MENU"],
                                                BT_PHASE["SUBMENU"],
                                                BT_PHASE["TARGET"])):
                return i
            self.nes.run_frames(1)
        raise AssertionError(
            f"no scheduled party actor owned an interactive phase within "
            f"{limit} frames (act_actor={self.u8('act_actor')} "
            f"cb_turn={self.u8('cb_turn'):#04x} "
            f"bt_phase={self.u8('bt_phase')})")

    def leave_battle(self, limit=360):
        assert self.in_battle(), "not in a battle"
        self.chord(self.BATTLE_EXIT)
        for _ in range(limit):
            self.nes.run_frames(1)
            if not self.in_battle():
                break
        else:
            raise AssertionError("the battle never exited")
        if self.u8("demo_redraw") != 0:
            self.wait_ready()
        self.nes.run_frames(20)

    def overlay_bytes(self):
        """-> the 288 M2-E overlay bytes, $04A2-$05C1.

        ON `BattleSession` RATHER THAN ON `OverlaySession`, so the PRODUCTION
        ROM's overlay can be read too. The instrumented poison tests run
        there deliberately: only the fixture has a battle-side writer, and
        without one the production overlay simply keeps exploration's values
        through a battle -- so a restoration test on it would pass whether or
        not reconstruction happened. `BOV_BASE` and `BOV_SIZE` are defined
        below and resolve at call time.
        """
        return bytes(self.nes.cpu_read(BOV_BASE + i)
                     for i in range(BOV_SIZE))

    def nt_tile(self, col, row):
        return self.nes.ppu.vram_read(NT_BASE + row * 32 + col)

    def nt_span(self, col, row, length):
        return [self.nt_tile(col + i, row) for i in range(length)]

    def live_sprites(self):
        """Every OAM entry the hardware would draw, as dicts."""
        out = []
        for i in range(64):
            y = self.nes.ppu.oam[i * 4]
            if y >= 0xEF:
                continue
            out.append({"slot": i, "y": y + 1,
                        "tile": self.nes.ppu.oam[i * 4 + 1],
                        "attr": self.nes.ppu.oam[i * 4 + 2],
                        "x": self.nes.ppu.oam[i * 4 + 3]})
        return out

    def sprites_per_scanline(self):
        """-> the worst scanline's sprite count, and which scanline.

        Every sprite is 8 pixels tall here: the battle metasprite is six 8x8
        cells, not an 8x16 arrangement.
        """
        worst, at = 0, None
        for line in range(240):
            n = sum(1 for s in self.live_sprites()
                    if s["y"] <= line < s["y"] + 8)
            if n > worst:
                worst, at = n, line
        return worst, at

    def exploration_snapshot(self):
        """Everything §5 requires preserved across a battle."""
        return {
            "map": self.u8("demo_map"),
            "mt_x": self.u8("player_mt_x"),
            "mt_y": self.u8("player_mt_y"),
            "dir": self.u8("player_dir"),
            "step": self.u8("player_step"),
            "cam_x": self.u8("cam_x") | (self.u8_at(self.addr("cam_x") + 1) << 8),
            "cam_y": self.u8("cam_y") | (self.u8_at(self.addr("cam_y") + 1) << 8),
            "ppu_mask": self.u8("ppu_mask"),
            "sup": (self.u8("trans_sup_valid"), self.u8("trans_sup_x"),
                    self.u8("trans_sup_y")),
            "act_pending": self.u8("act_pending"),
            "party_id": [self.u8_at(self.addr("pty_id") + i) for i in range(4)],
            "party_hp": [self.u8_at(self.addr("pty_hp_lo") + i)
                         | (self.u8_at(self.addr("pty_hp_hi") + i) << 8)
                         for i in range(4)],
            "pty_bad": self.u8("pty_bad"),
            "ent_def": [self.u8_at(self.addr("ent_def") + i) for i in range(8)],
            "chr_r0": self.u8_at(self.addr("mmc3_banks") + 0),
            "chr_r1": self.u8_at(self.addr("mmc3_banks") + 1),
            "chr_r2": self.u8_at(self.addr("mmc3_banks") + 2),
            "prg_a": self.u8_at(self.addr("mmc3_banks") + 6),
            "prg_b": self.u8_at(self.addr("mmc3_banks") + 7),
        }


# -------------------------------- M2-E: the scene overlay -------------------
#: The approved overlay, mirrored from src/world/world.inc. Headquarters
#: decision D4 approves EXACTLY this range, and `HostSceneOverlayDeclaration`
#: pins these three against the linked artifact so the mirror cannot drift --
#: the lesson `HostBattlePanelMirror` records.
BOV_BASE = 0x04A2
BOV_END = 0x05C2
BOV_SIZE = 288

#: `src/world/overlay_probe.s`. The qualification-only consumer's result
#: block, at the END of the overlay, and its pattern repertoire.
OVP_RESULT = 284
OVP_MAGIC = 0x5A
OVP_PATTERNS = 5
OVP_NO_PASS = 0xFF
#: The four CONSTANT patterns. The fifth is the address's own low byte, which
#: is computed rather than tabulated -- see overlay_probe.s's header.
OVP_CONSTANTS = (0x00, 0xFF, 0xAA, 0x55)

OVERLAY_ROM = BUILD / "jrpg-overlay-fixture.nes"
OVERLAY_MAP = BUILD / "jrpg-overlay-fixture.map"
OVERLAY_DBG = BUILD / "jrpg-overlay-fixture.dbg"


def require_overlay_build():
    missing = [str(p) for p in (OVERLAY_ROM, OVERLAY_MAP, OVERLAY_DBG)
               if not p.exists()]
    if missing:
        raise unittest.SkipTest("run `make overlay-fixture` first; missing: "
                                + ", ".join(missing))


def overlay_expected(index):
    """-> the 288 bytes pass `index` should have written.

    THE INDEPENDENT EXPECTATION. Computed here from the pattern rule rather
    than read back out of the ROM's own tables, so a wrong table and a wrong
    write cannot agree with each other.
    """
    if index < len(OVP_CONSTANTS):
        return bytes([OVP_CONSTANTS[index]]) * BOV_SIZE
    # The address-dependent pass: each byte holds its own address's low byte.
    return bytes((BOV_BASE + i) & 0xFF for i in range(BOV_SIZE))


def confirm_owned_turn(s, run=None):
    """Answer the owned party turn with ONE press, stepping past the dead.

    **THE ONE DEFINITION OF THIS, BECAUSE THERE WERE THREE.**
    `advance_to_next_actor`, `reach_actor_change` and
    `run_until_actor_changes` each carried their own copy of "press A while a
    party turn is owned", and 023-D's adoption broke all three identically:
    the demonstration dispatch accepted any target, the adopted resolver
    REFUSES one that is not alive -- pre-commit, consuming no turn, reporting
    NO TARGET -- so once a member kills a grub the cursor still points at it
    and no later confirm completes a turn. Five tests in the first adoption
    gate run failed as "the scheduler never published an actor other than 1".

    The target cursor does not skip defeated enemies; that is a recorded
    limitation of the shipped build, not something a harness may paper over.
    So the harness steps past them, which is what a player does.

    `run` is an optional frame-advance callable, for the instrumented
    callers that must keep measuring across the press -- the third copy of
    this loop used `run(2)` rather than `run_frames(2)`, which is the only
    reason it could not be collapsed verbatim.

    Returns True if a press was issued.
    """
    if run is None:
        run = s.nes.run_frames
    if s.u8("cb_turn") < 0x40 or s.u8("act_actor") >= PTY_MAX:
        return False
    if s.u8("bt_phase") not in (BT_PHASE["MENU"], BT_PHASE["TARGET"]):
        return False
    press = BUTTON_A
    if s.u8("bt_phase") == BT_PHASE["TARGET"]:
        flags = s.u8("cb_flags", CB_ENEMY_BASE + s.u8("bt_target"))
        if not (flags & CB_F_LIVE and flags & CB_F_ALIVE):
            press = BUTTON_RIGHT
    # **ONE FRAME AT A TIME WHILE THE BUTTON IS DOWN**, so a caller that is
    # measuring can see the frame the actor changes on. Advancing two frames
    # per press overshot the change by up to three frames, by which point the
    # NMI had drained the publication redraw -- `test_a_steady_battle_frame_
    # queues_nothing` then measured 0 where 48 or 66 was required, and read as
    # a lost redraw rather than a late look.
    s.nes.set_buttons(0, press)
    before = s.u8("bt_actor")
    for _ in range(2):
        run(1)
        if s.u8("bt_actor") != before:
            break
    s.nes.set_buttons(0, 0)
    return True


#: **A TURN NOW TAKES THE READING HOLD LONGER TO COMPLETE.** 023-D.1 withholds
#: the command prompt for `BT_READ_FRAMES` after the outcome, and retirement
#: waits for that timer, so every loop with a per-turn frame budget needs the
#: extra headroom. Four tests and three Mesen checks failed on budgets that
#: had been generous before the hold existed.
TURN_FRAMES = 200


class ResolverSession(BattleSession):
    """A booted M2-F.3 resolver fixture, for the test-hook cases only."""

    ARTIFACTS = staticmethod(lambda: (RESOLVER_ROM, RESOLVER_MAP,
                                      RESOLVER_DBG))
    REQUIRE = staticmethod(lambda: require_resolver_build())

class OverlaySession(BattleSession):
    """A booted M2-E overlay-qualification build.

    THE PRODUCTION SCENE LIFECYCLE, with one extra consumer. 021-B §5 asks
    for the fixture to use the real lifecycle rather than a harness of its
    own, so this is `BattleSession` with different artifacts: the same
    gestures, the same `enter_battle` and `leave_battle`, and the battle-side
    writer running inside `battle_enter`'s loop.
    """

    ARTIFACTS = staticmethod(lambda: (OVERLAY_ROM, OVERLAY_MAP, OVERLAY_DBG))
    REQUIRE = staticmethod(lambda: require_overlay_build())

    def overlay(self):
        """-> the 288 overlay bytes, as read from RAM."""
        return bytes(self.nes.cpu_read(BOV_BASE + i) for i in range(BOV_SIZE))

    def probe_result(self):
        """-> (magic, pattern_index, mismatches, frames) from the overlay."""
        at = BOV_BASE + OVP_RESULT
        return tuple(self.nes.cpu_read(at + i) for i in range(4))


def cbv_offsets():
    """{combat field name: its offset inside the 235-byte model}.

    022-E.2-R §3 needs model bytes read at the initializer's or the
    maintenance call's return rather than from live RAM, and a snapshot is a
    flat list. **EVERY symbol inside the model's extent is included, not just
    `CB_ARRAYS`** -- the first version covered the arrays only and a lookup of
    `cb_round` raised `KeyError` in the middle of a formation test. The extent
    comes from the live symbol table, so it cannot drift from `ram_world.s`;
    `HostCombatOverlayLedger` is what proves the ledger itself.
    """
    sym = world_symbols()
    base = sym["cbv_base"]
    return {n: v - base for n, v in sym.items()
            if isinstance(v, int) and base <= v < base + CBV_SIZE}
