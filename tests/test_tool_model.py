#!/usr/bin/env python3
"""TOOL tests: the verification emulator's hardware models.

These test the instrument, not the ROM, so that a result obtained with the
emulator can be attributed correctly. See tests/support.py for the evidence
classes.
"""
import unittest

import support   # must come first: it puts tools/ on sys.path

from nesemu import nes as nes_mod  # noqa: E402


class ToolDmcDmaModel(unittest.TestCase):
    """The DMC DMA cycle-stealing model.

    Deliberately an approximation, and the approximations are asserted here so
    that nobody mistakes it for cycle-exact: the fetch interval comes from the
    rate index rather than from a modelled output unit, every fetch is charged
    the pessimistic 4 cycles, and the extra reads a collision causes on
    $2007/$4016/$4017 are not reproduced.
    """

    def test_ntsc_period_table_matches_the_documented_values(self):
        self.assertEqual(len(nes_mod.DMC_PERIODS_NTSC), 16)
        self.assertEqual(nes_mod.DMC_PERIODS_NTSC[0], 428)
        self.assertEqual(nes_mod.DMC_PERIODS_NTSC[15], 54,
                         "the fastest NTSC DMC period is 54 CPU cycles")

    def test_fetch_cost_is_the_pessimistic_documented_value(self):
        self.assertEqual(nes_mod.DMC_FETCH_CYCLES, 4,
                         "a DMC fetch halts the CPU for 3 or 4 cycles; the "
                         "model charges 4")
        self.assertEqual(nes_mod.DMC_DURING_OAM_EXTRA, 2,
                         "a fetch inside an OAM DMA costs 2 extra in the "
                         "common case")

    def test_model_is_off_by_default(self):
        s = support.Session()
        self.assertFalse(s.nes.model_dmc_dma)
        s.frames(10)
        self.assertEqual(s.nes.dmc_stolen_cycles, 0)

    def test_no_cycles_are_stolen_while_the_dmc_is_silent(self):
        s = support.Session(model_dmc_dma=True)
        s.frames(30)
        self.assertEqual(s.nes.dmc_fetches, 0,
                         "the menu plays nothing, so nothing should be stolen")

    def test_cycles_are_stolen_while_the_dmc_is_playing(self):
        s = support.Session(model_dmc_dma=True)
        s.open_menu_item(support.MENU_AUDIO)
        for _ in range(4):           # select DMC
            s.press(support.BUTTON_DOWN)
        s.press(support.BUTTON_A)
        s.frames(40)
        self.assertGreater(s.nes.dmc_fetches, 0)
        self.assertEqual(s.nes.dmc_stolen_cycles,
                         s.nes.dmc_fetches * nes_mod.DMC_FETCH_CYCLES,
                         "outside an OAM DMA every fetch costs the flat rate")

    def test_steal_rate_matches_the_rate_index(self):
        """One fetch per 8 timer periods, so the fastest rate steals the most.

        Measured on the menu, which writes no APU register. On a screen that
        plays audio the ROM rewrites the whole $4015 enable mask, which clears
        the DMC bit and restarts the interval -- realistic, but it makes the
        rate unmeasurable.
        """
        s = support.Session(model_dmc_dma=True)
        s.frames(5)
        s.nes.apu_regs[0x13] = 4
        s.nes.apu_regs[0x15] |= 0x10
        for rate, expected_period in ((0x0F, 54 * 8), (0x00, 428 * 8)):
            s.nes.apu_regs[0x10] = rate
            s.nes._dmc_next_fetch = None
            s.nes.dmc_fetches = 0
            start = s.nes.cpu.cycles
            s.frames(20)
            elapsed = s.nes.cpu.cycles - start
            observed = elapsed / max(s.nes.dmc_fetches, 1)
            self.assertAlmostEqual(observed, expected_period, delta=expected_period * 0.3,
                                   msg=f"rate index {rate:#x}")


if __name__ == "__main__":
    unittest.main()
