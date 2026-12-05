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
